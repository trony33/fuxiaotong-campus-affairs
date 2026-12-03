"""会话、领域 Agent 问答与 A/B 领域定制对比路由。"""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.agent.orchestrator import run_domain_agent_turn, run_domain_comparison
from app.auth import AuthContext, get_current_auth
from app.database import get_db
from app.models import Citation, Conversation, Message, Policy, PolicyVersion, ToolCallLog, utcnow
from app.schemas import (
    CitationDTO,
    CompareAgentRequest,
    CompareAgentResponse,
    ConversationCreateRequest,
    ConversationDetailDTO,
    ConversationMessageRequest,
    ConversationSummaryDTO,
    MessageDTO,
    SendMessageResponse,
    StructuredAnswerDTO,
    ToolTraceDTO,
)

router = APIRouter(tags=["conversations"])


def _serialize_message(db: Session, msg: Message) -> MessageDTO:
    structured: StructuredAnswerDTO | None = None
    if msg.role == "ASSISTANT" and msg.answer is not None:
        ans = msg.answer
        citations: list[CitationDTO] = []
        primary_policy_id: int | None = None
        for c in msg.citations:
            pv = c.policy_version
            if pv is None:
                continue
            pol = pv.policy
            if primary_policy_id is None and pol is not None:
                primary_policy_id = pol.policy_id
            citations.append(
                CitationDTO(
                    policy_id=pv.policy_id,
                    policy_version_id=pv.policy_version_id,
                    version_no=pv.version_no,
                    policy_name=pol.title if pol else f"政策#{pv.policy_id}",
                    publisher=pol.department.name if (pol and pol.department) else "学校官方部门",
                    official_url=pv.official_url,
                    last_verified_at=pv.last_verified_at,
                    expiry_status=pv.expiry_status,
                    excerpt=c.excerpt,
                )
            )
        logs = db.execute(
            select(ToolCallLog)
            .where(ToolCallLog.message_id == msg.message_id)
            .order_by(ToolCallLog.tool_call_id)
        ).scalars().all()
        tool_traces = [
            ToolTraceDTO(
                tool_name=log.tool_name,
                request_summary=json.loads(log.request_json) if log.request_json else {},
                result_code=log.result_code,
                result_summary=log.result_summary,
                policy_version_id=log.policy_version_id,
                latency_ms=log.latency_ms,
            )
            for log in logs
        ]
        structured = StructuredAnswerDTO(
            badge=ans.badge,
            answer=ans.answer_text,
            conditions=ans.conditions_text,
            intent=msg.intent_code or "EXPLANATION",
            risk_level=msg.risk_level or "LOW",
            gate_result=ans.gate_result,
            gate_reason=ans.gate_reason,
            needs_clarification=ans.needs_clarification,
            clarification_options=json.loads(ans.clarification_options_json or "[]"),
            steps=json.loads(ans.steps_json or "[]"),
            materials=json.loads(ans.materials_json or "[]"),
            risk_notes=json.loads(ans.risk_notes_json or "[]"),
            citations=citations,
            suggested_actions=json.loads(ans.suggested_actions_json or "[]"),
            tool_traces=tool_traces,
            model_provider=msg.model_provider or "deterministic-domain-engine",
            model_name=msg.model_name or "fuxiaotong-rule-rag-v1",
            latency_ms=msg.latency_ms or 0,
            primary_policy_id=primary_policy_id,
        )

    return MessageDTO(
        message_id=msg.message_id,
        conversation_id=msg.conversation_id,
        role=msg.role,
        content=msg.content,
        intent_code=msg.intent_code,
        risk_level=msg.risk_level,
        model_provider=msg.model_provider,
        model_name=msg.model_name,
        latency_ms=msg.latency_ms,
        created_at=msg.created_at,
        structured=structured,
    )


def _get_owned_conversation(db: Session, conversation_id: int, user_id: int) -> Conversation:
    stmt = (
        select(Conversation)
        .options(
            joinedload(Conversation.messages).joinedload(Message.answer),
            joinedload(Conversation.messages)
            .joinedload(Message.citations)
            .joinedload(Citation.policy_version)
            .joinedload(PolicyVersion.policy)
            .joinedload(Policy.department),
        )
        .where(
            Conversation.conversation_id == conversation_id,
            Conversation.deleted_at.is_(None),
        )
    )
    conv = db.execute(stmt).unique().scalar_one_or_none()
    if conv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "CONVERSATION_NOT_FOUND", "message": "会话不存在或已删除"},
        )
    if conv.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "FORBIDDEN_RESOURCE", "message": "无权访问他人会话记录"},
        )
    return conv


@router.get("/conversations", response_model=list[ConversationSummaryDTO])
def list_conversations(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[ConversationSummaryDTO]:
    stmt = (
        select(Conversation)
        .options(joinedload(Conversation.messages).joinedload(Message.answer))
        .where(Conversation.user_id == auth.user_id, Conversation.deleted_at.is_(None))
        .order_by(Conversation.updated_at.desc())
        .limit(30)
    )
    convs = db.execute(stmt).unique().scalars().all()
    items: list[ConversationSummaryDTO] = []
    for c in convs:
        active_msgs = [m for m in c.messages if m.deleted_at is None]
        user_msgs = [m for m in active_msgs if m.role == "USER"]
        assistant_msgs = [m for m in active_msgs if m.role == "ASSISTANT"]
        last_badge = assistant_msgs[-1].answer.badge if (assistant_msgs and assistant_msgs[-1].answer) else ""
        items.append(
            ConversationSummaryDTO(
                conversation_id=c.conversation_id,
                title=c.title,
                status=c.status,
                message_count=len(active_msgs),
                last_question=user_msgs[-1].content if user_msgs else "",
                last_badge=last_badge,
                created_at=c.created_at,
                updated_at=c.updated_at,
            )
        )
    return items


@router.post("/conversations", response_model=ConversationSummaryDTO, status_code=status.HTTP_201_CREATED)
def create_conversation(
    payload: ConversationCreateRequest | None = None,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ConversationSummaryDTO:
    title = (payload.title.strip() if payload and payload.title else "新办事咨询")
    conv = Conversation(user_id=auth.user_id, title=title)
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return ConversationSummaryDTO(
        conversation_id=conv.conversation_id,
        title=conv.title,
        status=conv.status,
        message_count=0,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
    )


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailDTO)
def get_conversation(
    conversation_id: int,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ConversationDetailDTO:
    conv = _get_owned_conversation(db, conversation_id, auth.user_id)
    active_msgs = [m for m in conv.messages if m.deleted_at is None]
    return ConversationDetailDTO(
        conversation_id=conv.conversation_id,
        title=conv.title,
        status=conv.status,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        messages=[_serialize_message(db, m) for m in active_msgs],
    )


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(
    conversation_id: int,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> None:
    conv = _get_owned_conversation(db, conversation_id, auth.user_id)
    conv.deleted_at = utcnow()
    conv.status = "DELETED"
    db.commit()


@router.post("/conversations/{conversation_id}/messages", response_model=SendMessageResponse)
def send_conversation_message(
    conversation_id: int,
    payload: ConversationMessageRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> SendMessageResponse:
    """提交用户问题，触发领域 Agent 编排器并返回结构化回答与工具轨迹。"""
    conv = _get_owned_conversation(db, conversation_id, auth.user_id)
    structured, user_msg, assistant_msg = run_domain_agent_turn(
        db=db,
        user=auth.user,
        question=payload.question,
        conversation=conv,
        persist_messages=True,
    )
    assert user_msg is not None and assistant_msg is not None

    return SendMessageResponse(
        conversation_id=conv.conversation_id,
        user_message=MessageDTO(
            message_id=user_msg.message_id,
            conversation_id=conv.conversation_id,
            role=user_msg.role,
            content=user_msg.content,
            created_at=user_msg.created_at,
        ),
        assistant_message=MessageDTO(
            message_id=assistant_msg.message_id,
            conversation_id=conv.conversation_id,
            role=assistant_msg.role,
            content=assistant_msg.content,
            intent_code=assistant_msg.intent_code,
            risk_level=assistant_msg.risk_level,
            model_provider=assistant_msg.model_provider,
            model_name=assistant_msg.model_name,
            latency_ms=assistant_msg.latency_ms,
            created_at=assistant_msg.created_at,
            structured=structured,
        ),
    )


@router.post("/agent/compare", response_model=CompareAgentResponse)
def compare_domain_agent(
    payload: CompareAgentRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> CompareAgentResponse:
    """领域定制前后 A/B 对比接口：直观展示通用裸模型 vs 福晓通领域 Agent 的差异。"""
    return run_domain_comparison(db=db, user=auth.user, question=payload.question)
