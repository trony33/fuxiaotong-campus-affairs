"""受控工具白名单注册表（Controlled Tools）与审计日志记录。

Agent 严禁直接执行任意 SQL 或越权操作，所有查询与受控写入必须经由本注册表。
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models import (
    Checklist,
    ChecklistItem,
    Department,
    Favorite,
    Feedback,
    Policy,
    PolicyVersion,
    Reminder,
    ToolCallLog,
)


ALLOWED_TOOLS = frozenset({
    "PolicySearchTool",
    "PolicyDetailTool",
    "ChecklistTool",
    "ReminderTool",
    "ContactTool",
    "HistoryFavoriteTool",
    "FeedbackTool",
})


@dataclass(slots=True)
class PolicyEvidenceCandidate:
    """检索返回的政策候选与状态快照。"""

    policy: Policy
    version: PolicyVersion
    department: Department
    audiences: list[str]
    relevance_score: float
    audience_matched: bool
    is_publishable_evidence: bool
    block_reason: str | None = None  # UNVERIFIED / EXPIRED / AUDIENCE_MISMATCH / OFFLINE


@dataclass(slots=True)
class ToolExecutionRecord:
    tool_name: str
    request_summary: dict
    result_code: str
    result_summary: str
    policy_version_id: int | None
    latency_ms: int


@dataclass(slots=True)
class PolicySearchResult:
    valid_evidences: list[PolicyEvidenceCandidate] = field(default_factory=list)
    blocked_candidates: list[PolicyEvidenceCandidate] = field(default_factory=list)
    target_education_level: str | None = None


def _matches_education_level(audiences: list[str], target_level: str | None) -> bool:
    if not audiences or not target_level:
        return True
    if "全员" in audiences or "全体学生" in audiences:
        return True
    return target_level in audiences


def _compute_keyword_score(policy: Policy, version: PolicyVersion, keywords: list[str], raw_query: str) -> float:
    haystack = " ".join([
        policy.title,
        policy.matter_name,
        policy.summary,
        version.keywords,
        version.conditions_text,
        version.process_text,
        version.materials_text,
        version.source_excerpt,
    ]).lower()
    score = 0.0
    for kw in keywords:
        token = kw.lower().strip()
        if not token:
            continue
        if token in policy.title.lower():
            score += 4.0
        elif token in version.keywords.lower():
            score += 3.0
        elif token in haystack:
            score += 1.5

    # 额外匹配原问句中的 2 字以上片段（处理用户直接输入特定政策词）
    for key_term in (
        "请假", "销假", "病假", "事假", "国家奖学金", "励志奖学金", "助学金", "综合奖学金", "兼得",
        "缓考", "选课", "退补选", "转专业", "学分认定", "休学", "复学", "四六级", "四级", "六级",
        "就业", "三方", "网签", "校园网", "wifi", "断网", "报修", "研究生", "本科",
    ):
        if key_term.lower() in raw_query.lower() and key_term.lower() in haystack:
            score += 2.5
    return score


class ControlledToolRegistry:
    """受控工具白名单调度器：负责参数边界校验、权限过滤与调用审计。"""

    def __init__(
        self,
        db: Session,
        user_id: int,
        conversation_id: int | None = None,
        persist_logs: bool = True,
    ) -> None:
        self.db = db
        self.user_id = user_id
        self.conversation_id = conversation_id
        self.persist_logs = persist_logs
        self.traces: list[ToolExecutionRecord] = []
        self._pending_log_models: list[ToolCallLog] = []

    def _record_call(
        self,
        tool_name: str,
        request_summary: dict,
        result_code: str,
        result_summary: str,
        latency_ms: int,
        policy_version_id: int | None = None,
    ) -> None:
        if tool_name not in ALLOWED_TOOLS:
            raise ValueError(f"工具 {tool_name} 不在受控白名单中")
        record = ToolExecutionRecord(
            tool_name=tool_name,
            request_summary=request_summary,
            result_code=result_code,
            result_summary=result_summary,
            policy_version_id=policy_version_id,
            latency_ms=latency_ms,
        )
        self.traces.append(record)
        if self.persist_logs:
            log = ToolCallLog(
                user_id=self.user_id,
                conversation_id=self.conversation_id,
                tool_name=tool_name,
                request_json=json.dumps(request_summary, ensure_ascii=False),
                result_summary=result_summary,
                result_code=result_code,
                policy_version_id=policy_version_id,
                latency_ms=latency_ms,
            )
            self.db.add(log)
            self._pending_log_models.append(log)

    def bind_logs_to_message(self, message_id: int) -> None:
        for log in self._pending_log_models:
            log.message_id = message_id

    def policy_search(
        self,
        matter_code: str | None,
        keywords: list[str],
        raw_query: str,
        education_level: str | None,
    ) -> PolicySearchResult:
        """PolicySearchTool：按事务、画像、关键词和版本状态检索，并按权威层级/时效排序。"""
        start = time.perf_counter()
        stmt = (
            select(Policy)
            .options(
                joinedload(Policy.department),
                joinedload(Policy.audiences),
                joinedload(Policy.versions),
            )
            .where(Policy.deleted_at.is_(None))
        )
        if matter_code:
            stmt = stmt.where(Policy.matter_code == matter_code)

        policies = self.db.execute(stmt).unique().scalars().all()
        valid: list[PolicyEvidenceCandidate] = []
        blocked: list[PolicyEvidenceCandidate] = []

        for policy in policies:
            if not policy.versions:
                continue
            # 优先选取最新已发布版本，若没有已发布版本则取最新版本以便判断是否为待核验草稿
            published_versions = [v for v in policy.versions if v.status == "PUBLISHED"]
            version = published_versions[0] if published_versions else policy.versions[0]

            score = _compute_keyword_score(policy, version, keywords, raw_query)
            if score < 2.0:
                continue

            edu_audiences = [a.audience_value for a in policy.audiences if a.audience_type == "EDUCATION_LEVEL"]
            audience_ok = _matches_education_level(edu_audiences, education_level)

            block_reason: str | None = None
            if policy.status == "OFFLINE":
                block_reason = "OFFLINE"
            elif policy.status != "PUBLISHED" or version.status != "PUBLISHED":
                block_reason = "UNVERIFIED"
            elif version.expiry_status == "EXPIRED":
                block_reason = "EXPIRED"
            elif not audience_ok:
                block_reason = "AUDIENCE_MISMATCH"

            cand = PolicyEvidenceCandidate(
                policy=policy,
                version=version,
                department=policy.department,
                audiences=edu_audiences,
                relevance_score=score,
                audience_matched=audience_ok,
                is_publishable_evidence=block_reason is None,
                block_reason=block_reason,
            )
            if block_reason is None:
                valid.append(cand)
            else:
                blocked.append(cand)

        # 排序规则：适用对象匹配 > 官方层级 > 时效状态(VALID 优先于 MAY_EXPIRE) > 关键词相关度
        def _sort_key(c: PolicyEvidenceCandidate) -> tuple:
            expiry_rank = 0 if c.version.expiry_status == "VALID" else 1
            return (
                0 if c.audience_matched else 1,
                c.policy.authority_level,
                expiry_rank,
                -c.relevance_score,
            )

        valid.sort(key=_sort_key)
        blocked.sort(key=lambda c: (-c.relevance_score, c.policy.authority_level))

        latency_ms = max(1, int((time.perf_counter() - start) * 1000))
        top_pv_id = valid[0].version.policy_version_id if valid else (blocked[0].version.policy_version_id if blocked else None)
        result_code = "OK" if valid else ("BLOCKED_BY_STATUS" if blocked else "NO_MATCH")
        summary = (
            f"命中 {len(valid)} 条已发布有效证据"
            + (f"（主证据版本 v{valid[0].version.version_no}）" if valid else "")
            + (f"，另有 {len(blocked)} 条候选因状态/适用范围被门禁过滤" if blocked else "")
        )
        self._record_call(
            tool_name="PolicySearchTool",
            request_summary={
                "matter_code": matter_code,
                "education_level": education_level or "未指定",
                "keywords": keywords[:6],
            },
            result_code=result_code,
            result_summary=summary,
            latency_ms=latency_ms,
            policy_version_id=top_pv_id,
        )
        return PolicySearchResult(
            valid_evidences=valid[:3],
            blocked_candidates=blocked[:3],
            target_education_level=education_level,
        )

    def policy_detail(self, policy_id: int) -> PolicyEvidenceCandidate | None:
        """PolicyDetailTool：校验政策与版本状态后返回完整结构化详情。"""
        start = time.perf_counter()
        stmt = (
            select(Policy)
            .options(
                joinedload(Policy.department),
                joinedload(Policy.audiences),
                joinedload(Policy.versions),
            )
            .where(Policy.policy_id == policy_id, Policy.deleted_at.is_(None))
        )
        policy = self.db.execute(stmt).unique().scalar_one_or_none()
        latency_ms = max(1, int((time.perf_counter() - start) * 1000))
        if policy is None or not policy.versions:
            self._record_call(
                tool_name="PolicyDetailTool",
                request_summary={"policy_id": policy_id},
                result_code="NOT_FOUND",
                result_summary=f"未找到政策 ID={policy_id}",
                latency_ms=latency_ms,
            )
            return None
        published_versions = [v for v in policy.versions if v.status == "PUBLISHED"]
        version = published_versions[0] if published_versions else policy.versions[0]
        is_valid = policy.status == "PUBLISHED" and version.status == "PUBLISHED" and version.expiry_status != "EXPIRED"
        self._record_call(
            tool_name="PolicyDetailTool",
            request_summary={"policy_id": policy_id},
            result_code="OK" if is_valid else "NON_PUBLISHABLE",
            result_summary=f"读取政策《{policy.title}》版本 {version.version_no}（状态 {version.status}/{version.expiry_status}）",
            latency_ms=latency_ms,
            policy_version_id=version.policy_version_id,
        )
        return PolicyEvidenceCandidate(
            policy=policy,
            version=version,
            department=policy.department,
            audiences=[a.audience_value for a in policy.audiences if a.audience_type == "EDUCATION_LEVEL"],
            relevance_score=10.0,
            audience_matched=True,
            is_publishable_evidence=is_valid,
            block_reason=None if is_valid else "UNVERIFIED",
        )

    def extract_checklist_draft(self, version: PolicyVersion, leave_type: str | None = None) -> list[str]:
        """ChecklistTool（只读草案模式）：将政策材料字段拆解为标准清单项，待用户确认后再写入数据库。"""
        start = time.perf_counter()
        raw_lines = [line.strip(" -•·0123456789.、") for line in version.materials_text.splitlines() if line.strip()]
        items: list[str] = []
        for line in raw_lines:
            if leave_type == "病假" and "事假适用" in line:
                continue
            if leave_type == "事假" and "病假必需" in line:
                continue
            items.append(line)
        latency_ms = max(1, int((time.perf_counter() - start) * 1000))
        self._record_call(
            tool_name="ChecklistTool",
            request_summary={"mode": "DRAFT_PREVIEW", "policy_version_id": version.policy_version_id, "leave_type": leave_type},
            result_code="OK",
            result_summary=f"基于政策版本 v{version.version_no} 生成 {len(items)} 项待确认材料草案（未写入数据库）",
            latency_ms=latency_ms,
            policy_version_id=version.policy_version_id,
        )
        return items

    def create_checklist_confirmed(self, title: str, items: list[str], policy_id: int | None, source_note: str) -> Checklist:
        """ChecklistTool（用户确认写入模式）：持久化用户确认后的材料清单。"""
        start = time.perf_counter()
        checklist = Checklist(
            user_id=self.user_id,
            policy_id=policy_id,
            title=title,
            source_note=source_note,
        )
        self.db.add(checklist)
        self.db.flush()
        for idx, content in enumerate(items, start=1):
            self.db.add(
                ChecklistItem(
                    checklist_id=checklist.checklist_id,
                    item_order=idx,
                    content=content.strip(),
                    required_flag=True,
                    completed=False,
                )
            )
        self.db.flush()
        latency_ms = max(1, int((time.perf_counter() - start) * 1000))
        self._record_call(
            tool_name="ChecklistTool",
            request_summary={"mode": "CONFIRMED_SAVE", "policy_id": policy_id, "item_count": len(items)},
            result_code="OK",
            result_summary=f"用户确认后保存材料清单《{title}》（共 {len(items)} 项）",
            latency_ms=latency_ms,
        )
        return checklist

    def create_reminder_confirmed(
        self,
        title: str,
        remind_at: datetime,
        idempotency_key: str,
        policy_id: int | None = None,
        channel: str = "IN_APP",
        note: str = "",
    ) -> tuple[Reminder, bool]:
        """ReminderTool：用户确认后创建个人提醒，执行时间与幂等键校验。"""
        start = time.perf_counter()
        existing = self.db.execute(
            select(Reminder).where(
                Reminder.user_id == self.user_id,
                Reminder.idempotency_key == idempotency_key,
            )
        ).scalar_one_or_none()
        if existing is not None:
            latency_ms = max(1, int((time.perf_counter() - start) * 1000))
            self._record_call(
                tool_name="ReminderTool",
                request_summary={"idempotency_key": idempotency_key, "channel": channel},
                result_code="IDEMPOTENT_HIT",
                result_summary=f"命中幂等键，返回已存在的提醒 ID={existing.reminder_id}",
                latency_ms=latency_ms,
            )
            return existing, False

        remind_utc = remind_at if remind_at.tzinfo else remind_at.replace(tzinfo=timezone.utc)
        reminder = Reminder(
            user_id=self.user_id,
            policy_id=policy_id,
            title=title,
            remind_at=remind_utc,
            channel=channel,
            status="ACTIVE",
            idempotency_key=idempotency_key,
            note=note,
        )
        self.db.add(reminder)
        self.db.flush()
        latency_ms = max(1, int((time.perf_counter() - start) * 1000))
        self._record_call(
            tool_name="ReminderTool",
            request_summary={"title": title, "channel": channel, "policy_id": policy_id},
            result_code="OK",
            result_summary=f"创建站内提醒《{title}》（ID={reminder.reminder_id}）",
            latency_ms=latency_ms,
        )
        return reminder, True

    def lookup_contacts(self, matter_code: str | None = None, keyword: str | None = None) -> list[Department]:
        """ContactTool：只返回 status=VERIFIED 的学校负责部门官方联系方式。"""
        start = time.perf_counter()
        departments = self.db.execute(
            select(Department).where(Department.status == "VERIFIED")
        ).scalars().all()
        matched: list[Department] = []
        for dept in departments:
            if keyword and keyword in dept.name:
                matched.append(dept)
            elif matter_code == "SCHOLARSHIP" and "学生工作" in dept.name:
                matched.append(dept)
            elif matter_code == "ACADEMIC" and ("教务" in dept.name or "招生考试" in dept.name):
                matched.append(dept)
            elif matter_code == "LEAVE" and ("教务" in dept.name or "研究生" in dept.name):
                matched.append(dept)
            elif matter_code == "CAREER" and ("就业" in dept.name or "学生工作" in dept.name):
                matched.append(dept)
            elif matter_code == "CAMPUS_LIFE" and "网信" in dept.name:
                matched.append(dept)
        if not matched:
            matched = list(departments)
        latency_ms = max(1, int((time.perf_counter() - start) * 1000))
        self._record_call(
            tool_name="ContactTool",
            request_summary={"matter_code": matter_code, "keyword": keyword or ""},
            result_code="OK",
            result_summary=f"返回 {len(matched)} 个已核验官方部门联系渠道",
            latency_ms=latency_ms,
        )
        return matched

    def list_user_favorites(self) -> list[Favorite]:
        """HistoryFavoriteTool：按当前用户隔离读取政策收藏。"""
        start = time.perf_counter()
        items = self.db.execute(
            select(Favorite).where(Favorite.user_id == self.user_id).order_by(Favorite.created_at.desc())
        ).scalars().all()
        latency_ms = max(1, int((time.perf_counter() - start) * 1000))
        self._record_call(
            tool_name="HistoryFavoriteTool",
            request_summary={"action": "LIST_FAVORITES"},
            result_code="OK",
            result_summary=f"查询当前用户收藏记录 {len(items)} 条",
            latency_ms=latency_ms,
        )
        return list(items)

    def submit_feedback(self, reason_code: str, description: str, message_id: int | None = None) -> Feedback:
        """FeedbackTool：记录用户反馈，不污染政策知识库。"""
        start = time.perf_counter()
        fb = Feedback(
            user_id=self.user_id,
            message_id=message_id,
            reason_code=reason_code,
            description=description,
            status="PENDING",
        )
        self.db.add(fb)
        self.db.flush()
        latency_ms = max(1, int((time.perf_counter() - start) * 1000))
        self._record_call(
            tool_name="FeedbackTool",
            request_summary={"reason_code": reason_code, "message_id": message_id},
            result_code="OK",
            result_summary=f"已记录用户反馈 ID={fb.feedback_id}（等待知识管理员复核）",
            latency_ms=latency_ms,
        )
        return fb
