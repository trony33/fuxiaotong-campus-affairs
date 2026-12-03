"""证据门禁与风险分级引擎。

核心不变量：
1. 仅 PUBLISHED 且 expiry_status != EXPIRED 的政策版本可作为确定性依据；
2. 命中待核验/已过期/适用对象不匹配时，强制保守降级并解释原因；
3. 涉及动态截止日期时，必须标注风险并严禁编造固定日期。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.agent.planner import QueryPlan
from app.agent.tools import PolicyEvidenceCandidate, PolicySearchResult


@dataclass(slots=True)
class GateEvaluation:
    gate_result: str  # PASS / WARN / DEGRADED
    risk_level: str  # LOW / MEDIUM / HIGH / UNKNOWN
    badge: str
    gate_reason: str
    primary_evidence: PolicyEvidenceCandidate | None = None
    usable_evidences: list[PolicyEvidenceCandidate] = field(default_factory=list)
    risk_notes: list[str] = field(default_factory=list)
    degrade_code: str | None = None  # NO_EVIDENCE / UNVERIFIED / EXPIRED / AUDIENCE_MISMATCH / DYNAMIC_DEADLINE


def evaluate_evidence_gate(plan: QueryPlan, search_result: PolicySearchResult) -> GateEvaluation:
    """对检索结果执行确定性证据门禁审查。"""
    valid = search_result.valid_evidences
    blocked = search_result.blocked_candidates

    # 1. 有可用已发布有效证据
    if valid:
        primary = valid[0]
        risk_notes: list[str] = []
        gate_result = "PASS"
        risk_level = "LOW"
        badge = "已核验政策"
        gate_reason = f"命中已发布有效版本 v{primary.version.version_no}，来源与适用对象校验通过"
        degrade_code: str | None = None

        if primary.version.expiry_status == "MAY_EXPIRE":
            gate_result = "WARN"
            risk_level = "MEDIUM"
            badge = "临期需复核"
            risk_notes.append("该政策版本处于临期复核窗口，请办理前再核对学校最新通知。")

        if plan.asks_for_deadline and primary.version.has_dynamic_deadline:
            gate_result = "WARN"
            risk_level = "MEDIUM"
            badge = "时间未核验（动态日期）"
            degrade_code = "DYNAMIC_DEADLINE"
            gate_reason = "政策本身已核验，但年度截止日期为动态信息，门禁禁止根据往年日期推测"
            risk_notes.append("具体申报起止与截止日期属于年度动态信息，请以当年官方通知为准，切勿套用往年时间。")
        elif primary.version.has_dynamic_deadline:
            risk_notes.append("本事务年度申报时间随学年调整，请结合当年正式通知确认具体截止日。")

        return GateEvaluation(
            gate_result=gate_result,
            risk_level=risk_level,
            badge=badge,
            gate_reason=gate_reason,
            primary_evidence=primary,
            usable_evidences=valid,
            risk_notes=risk_notes,
            degrade_code=degrade_code,
        )

    # 2. 无有效证据，检查是否命中了被门禁拦截的候选，给出精准降级说明
    if blocked:
        top_blocked = blocked[0]
        reason = top_blocked.block_reason
        if reason == "UNVERIFIED":
            return GateEvaluation(
                gate_result="DEGRADED",
                risk_level="HIGH",
                badge="政策待核验（已拦截）",
                gate_reason=f"检索到《{top_blocked.policy.title}》，但版本 {top_blocked.version.version_no} 仍处于待核验状态，未完成双人复核发布",
                degrade_code="UNVERIFIED",
                risk_notes=[
                    "依据证据门禁规则，未完成双人核验发布的草稿不得作为确定性回答依据。",
                    "你可以前往管理端完成核验发布，或直接通过官方部门渠道核实最新规定。",
                ],
            )
        if reason == "EXPIRED":
            return GateEvaluation(
                gate_result="DEGRADED",
                risk_level="HIGH",
                badge="政策已过期（已拦截）",
                gate_reason=f"检索到《{top_blocked.policy.title}》（v{top_blocked.version.version_no}），但其时效状态为 EXPIRED",
                degrade_code="EXPIRED",
                risk_notes=[
                    "往年或已失效通知仅作归档留痕，不能直接套用到本学期办理。",
                    "请查看教务处/学工处最新正式通知，或添加个人提醒持续关注。",
                ],
            )
        if reason == "AUDIENCE_MISMATCH":
            actual_audiences = "、".join(top_blocked.audiences) if top_blocked.audiences else "特定群体"
            target = search_result.target_education_level or "你的当前学历"
            return GateEvaluation(
                gate_result="DEGRADED",
                risk_level="MEDIUM",
                badge="适用对象不匹配",
                gate_reason=f"仅检索到面向「{actual_audiences}」的政策《{top_blocked.policy.title}》，与目标对象「{target}」不匹配",
                degrade_code="AUDIENCE_MISMATCH",
                risk_notes=[
                    f"禁止将「{actual_audiences}」政策直接套用到「{target}」，以免办理要求或审批链路出错。",
                    "请核对你的办事画像设置，或联系对应主管培养部门（如研究生院/教务处）确认。",
                ],
            )

    # 3. 知识库完全未覆盖
    return GateEvaluation(
        gate_result="DEGRADED",
        risk_level="UNKNOWN",
        badge="知识库暂未覆盖",
        gate_reason="当前已发布知识库中未检索到足以支持确定性结论的政策证据",
        degrade_code="NO_EVIDENCE",
        risk_notes=[
            "为了避免模型凭常识猜测导致误导，福晓通在缺少官方证据时选择保守拒答。",
            "你可以补充更具体的事务关键词、联系已核验官方部门，或提交反馈由知识管理员收录核验。",
        ],
    )
