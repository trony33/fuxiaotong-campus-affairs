"""单事务领域 Agent 编排器（Orchestrator）。

完整串联：
用户输入 -> Guardrails -> Planner(意图/槽位/追问) -> ControlledTools(白名单+审计)
-> EvidenceGate(已发布/未过期/画像匹配/动态日期门禁) -> LLMAdapter(模型/离线兜底)
-> 持久化 Answer/Citation/ToolCallLog -> 返回统一结构化回答对象。
"""

from __future__ import annotations

import json
import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.evidence_gate import evaluate_evidence_gate
from app.agent.guardrails import check_input_guardrails
from app.agent.llm_adapter import generate_baseline_comparison, synthesize_domain_answer
from app.agent.planner import plan_query
from app.agent.tools import ControlledToolRegistry
from app.models import Answer, Citation, Conversation, Message, User, utcnow
from app.schemas import (
    BaselineComparisonDTO,
    CitationDTO,
    CompareAgentResponse,
    StructuredAnswerDTO,
    ToolTraceDTO,
)


def _format_profile_summary(user: User) -> tuple[str, str | None, dict]:
    profile = user.profile
    if not profile:
        return "未填写办事画像", None, {}
    parts = [p for p in [profile.education_level, profile.grade, profile.major, profile.campus] if p]
    snapshot = {
        "education_level": profile.education_level,
        "grade": profile.grade,
        "major": profile.major,
        "campus": profile.campus,
    }
    return (" · ".join(parts) if parts else "未填写办事画像"), profile.education_level, snapshot


def _build_suggested_actions(
    gate_result: str,
    degrade_code: str | None,
    has_materials: bool,
    has_citations: bool,
) -> list[str]:
    actions: list[str] = []
    if has_materials and gate_result in {"PASS", "WARN"}:
        actions.append("生成材料清单")
    if degrade_code in {"DYNAMIC_DEADLINE", "EXPIRED"} or gate_result == "WARN":
        actions.append("添加个人提醒")
    if has_citations:
        actions.append("查看完整来源")
    if gate_result == "DEGRADED":
        actions.append("查看负责部门")
        actions.append("浏览办事指南")
    actions.append("反馈问题")
    return list(dict.fromkeys(actions))


def run_domain_agent_turn(
    db: Session,
    user: User,
    question: str,
    conversation: Conversation | None = None,
    persist_messages: bool = True,
) -> tuple[StructuredAnswerDTO, Message | None, Message | None]:
    """执行一次完整的领域 Agent 对话轮次。"""
    t0 = time.perf_counter()
    profile_summary, profile_level, _snapshot = _format_profile_summary(user)

    # 读取同会话最近用户提问以支持多轮追问槽位补全
    recent_user_msgs: list[str] = []
    if conversation is not None:
        rows = db.execute(
            select(Message.content)
            .where(
                Message.conversation_id == conversation.conversation_id,
                Message.role == "USER",
                Message.deleted_at.is_(None),
            )
            .order_by(Message.message_id.desc())
            .limit(4)
        ).scalars().all()
        recent_user_msgs = list(reversed(rows))

    # 创建用户消息记录
    user_msg: Message | None = None
    if persist_messages and conversation is not None:
        user_msg = Message(
            conversation_id=conversation.conversation_id,
            user_id=user.user_id,
            role="USER",
            content=question.strip(),
        )
        db.add(user_msg)
        if conversation.title == "新办事咨询":
            conversation.title = question.strip()[:36]
        conversation.updated_at = utcnow()
        db.flush()

    registry = ControlledToolRegistry(
        db=db,
        user_id=user.user_id,
        conversation_id=conversation.conversation_id if conversation else None,
        persist_logs=persist_messages,
    )

    # 步骤 1：输入安全与能力边界守卫
    guard = check_input_guardrails(question)
    if not guard.allowed:
        latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
        structured = StructuredAnswerDTO(
            badge="能力边界拦截" if guard.reason_code == "POLICY_BOUNDARY_BLOCKED" else "超出服务范围",
            answer=guard.message,
            conditions=f"当前办事画像：{profile_summary}",
            intent="OUT_OF_SCOPE",
            risk_level="HIGH" if guard.reason_code == "POLICY_BOUNDARY_BLOCKED" else "LOW",
            gate_result="BLOCKED",
            gate_reason=guard.reason_code,
            needs_clarification=False,
            risk_notes=["福晓通仅提供已核验校园事务政策咨询与办事准备辅助，不替代学校审批。"],
            suggested_actions=["浏览办事指南", "查看负责部门"],
            tool_traces=[],
            latency_ms=latency_ms,
        )
        assistant_msg = _persist_assistant_message(db, user, conversation, structured, registry) if (persist_messages and conversation) else None
        return structured, user_msg, assistant_msg

    # 步骤 2：意图识别、查询改写与追问判断
    plan = plan_query(question, profile_level=profile_level, recent_user_messages=recent_user_msgs)
    if plan.needs_clarification:
        latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
        structured = StructuredAnswerDTO(
            badge="需补充关键条件",
            answer=plan.clarification_question,
            conditions=f"当前办事画像：{profile_summary}",
            intent=plan.intent_code,
            risk_level="LOW",
            gate_result="CLARIFY",
            gate_reason="缺少请假类型与天数关键条件，按单次最关键追问策略等待用户补充",
            needs_clarification=True,
            clarification_options=plan.clarification_options,
            suggested_actions=["浏览办事指南"],
            tool_traces=[],
            latency_ms=latency_ms,
        )
        assistant_msg = _persist_assistant_message(db, user, conversation, structured, registry) if (persist_messages and conversation) else None
        return structured, user_msg, assistant_msg

    # 步骤 3：调用受控工具检索政策与核验部门
    target_level = plan.explicit_education_level or profile_level
    search_result = registry.policy_search(
        matter_code=plan.matter_code,
        keywords=plan.expanded_keywords,
        raw_query=plan.effective_question,
        education_level=target_level,
    )

    # 步骤 4：执行确定性证据门禁
    gate = evaluate_evidence_gate(plan, search_result)

    checklist_draft: list[str] = []
    contacts = []
    if gate.primary_evidence is not None:
        if plan.intent_code in {"MATERIAL", "PROCESS", "EXPLANATION"} or gate.primary_evidence.version.materials_text:
            checklist_draft = registry.extract_checklist_draft(
                gate.primary_evidence.version,
                leave_type=plan.leave_type,
            )
    if gate.gate_result == "DEGRADED" or plan.asks_for_contact or plan.intent_code == "CONTACT":
        contacts = registry.lookup_contacts(matter_code=plan.matter_code)

    # 步骤 5：基于证据包合成结构化回答（支持 LLM 与离线兜底）
    effective_profile_label = (
        f"{target_level}（问题显式指定）"
        if (plan.explicit_education_level and plan.explicit_education_level != profile_level)
        else profile_summary
    )
    synthesis = synthesize_domain_answer(
        plan=plan,
        gate=gate,
        profile_summary=effective_profile_label,
        checklist_draft=checklist_draft,
        contacts=contacts,
    )

    citations: list[CitationDTO] = []
    for ev in gate.usable_evidences:
        citations.append(
            CitationDTO(
                policy_id=ev.policy.policy_id,
                policy_version_id=ev.version.policy_version_id,
                version_no=ev.version.version_no,
                policy_name=ev.policy.title,
                publisher=ev.department.name,
                official_url=ev.version.official_url,
                last_verified_at=ev.version.last_verified_at,
                expiry_status=ev.version.expiry_status,
                excerpt=ev.version.source_excerpt,
            )
        )

    tool_traces = [
        ToolTraceDTO(
            tool_name=t.tool_name,
            request_summary=t.request_summary,
            result_code=t.result_code,
            result_summary=t.result_summary,
            policy_version_id=t.policy_version_id,
            latency_ms=t.latency_ms,
        )
        for t in registry.traces
    ]
    latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
    suggested_actions = _build_suggested_actions(
        gate_result=gate.gate_result,
        degrade_code=gate.degrade_code,
        has_materials=bool(synthesis.materials),
        has_citations=bool(citations),
    )

    structured = StructuredAnswerDTO(
        badge=gate.badge,
        answer=synthesis.answer_text,
        conditions=synthesis.conditions_text,
        intent=plan.intent_code,
        risk_level=gate.risk_level,
        gate_result=gate.gate_result,
        gate_reason=gate.gate_reason,
        needs_clarification=False,
        steps=synthesis.steps,
        materials=synthesis.materials,
        risk_notes=gate.risk_notes,
        citations=citations,
        suggested_actions=suggested_actions,
        tool_traces=tool_traces,
        model_provider=synthesis.model_provider,
        model_name=synthesis.model_name,
        latency_ms=latency_ms,
        primary_policy_id=gate.primary_evidence.policy.policy_id if gate.primary_evidence else None,
    )

    assistant_msg = (
        _persist_assistant_message(db, user, conversation, structured, registry)
        if (persist_messages and conversation is not None)
        else None
    )
    return structured, user_msg, assistant_msg


def _persist_assistant_message(
    db: Session,
    user: User,
    conversation: Conversation,
    structured: StructuredAnswerDTO,
    registry: ControlledToolRegistry,
) -> Message:
    assistant_msg = Message(
        conversation_id=conversation.conversation_id,
        user_id=user.user_id,
        role="ASSISTANT",
        content=structured.answer,
        intent_code=structured.intent,
        risk_level=structured.risk_level,
        model_provider=structured.model_provider,
        model_name=structured.model_name,
        latency_ms=structured.latency_ms,
    )
    db.add(assistant_msg)
    db.flush()

    answer_row = Answer(
        message_id=assistant_msg.message_id,
        badge=structured.badge,
        answer_text=structured.answer,
        conditions_text=structured.conditions,
        steps_json=json.dumps(structured.steps, ensure_ascii=False),
        materials_json=json.dumps(structured.materials, ensure_ascii=False),
        risk_notes_json=json.dumps(structured.risk_notes, ensure_ascii=False),
        suggested_actions_json=json.dumps(structured.suggested_actions, ensure_ascii=False),
        clarification_options_json=json.dumps(structured.clarification_options, ensure_ascii=False),
        needs_clarification=structured.needs_clarification,
        gate_result=structured.gate_result,
        gate_reason=structured.gate_reason,
    )
    db.add(answer_row)

    for idx, cite in enumerate(structured.citations, start=1):
        db.add(
            Citation(
                message_id=assistant_msg.message_id,
                policy_version_id=cite.policy_version_id,
                field_name="source_excerpt",
                excerpt=cite.excerpt,
                citation_order=idx,
            )
        )

    registry.bind_logs_to_message(assistant_msg.message_id)
    conversation.updated_at = utcnow()
    db.commit()
    db.refresh(assistant_msg)
    return assistant_msg


def run_domain_comparison(db: Session, user: User, question: str) -> CompareAgentResponse:
    """发布会核心亮点：同屏对比“通用模型裸答”与“福晓通领域 Agent”。"""
    _summary, _level, profile_snapshot = _format_profile_summary(user)
    baseline_text, risks, model_label = generate_baseline_comparison(question)
    domain_answer, _, _ = run_domain_agent_turn(
        db=db,
        user=user,
        question=question,
        conversation=None,
        persist_messages=False,
    )
    highlights = [
        f"证据门禁结果：{domain_answer.gate_result}（{domain_answer.badge}）— {domain_answer.gate_reason}",
        f"受控工具调用：{len(domain_answer.tool_traces)} 次（全程脱敏审计，禁止直连数据库）",
        f"官方溯源引用：{len(domain_answer.citations)} 条不可变政策版本引用"
        if domain_answer.citations
        else "无可靠证据时主动保守降级，坚决不凭常识瞎猜",
        "可执行行动闭环：支持一键转化为个人材料清单、站内提醒或官方部门联系入口",
    ]
    return CompareAgentResponse(
        question=question,
        profile_snapshot=profile_snapshot,
        baseline=BaselineComparisonDTO(
            answer=baseline_text,
            risks_exposed=risks,
            has_citations=False,
            used_profile_filter=False,
            used_evidence_gate=False,
            model_label=model_label,
        ),
        domain_agent=domain_answer,
        highlights=highlights,
    )
