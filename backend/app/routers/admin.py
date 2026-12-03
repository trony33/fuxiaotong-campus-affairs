"""管理端知识运营路由：政策草稿、双人核验(录入人≠核验人)、版本发布/下线、反馈处理与审计日志。"""

from __future__ import annotations

import json
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.auth import AuthContext, require_roles
from app.database import get_db
from app.models import (
    AuditLog,
    Conversation,
    Department,
    Feedback,
    Policy,
    PolicyAudience,
    PolicyVersion,
    ToolCallLog,
    User,
    utcnow,
)
from app.routers.policies import serialize_department, serialize_version
from app.schemas import (
    AdminPolicyDraftCreate,
    AdminPublishRequest,
    AdminStatsDTO,
    AdminVerifyRequest,
    AuditLogDTO,
    FeedbackDTO,
    FeedbackHandleRequest,
    PolicyAudienceDTO,
    PolicyDetailDTO,
    ToolTraceDTO,
)

router = APIRouter(prefix="/admin", tags=["admin"])


def _write_audit(db: Session, actor_user_id: int, action: str, object_type: str, object_id: str, detail: dict) -> None:
    db.add(
        AuditLog(
            actor_user_id=actor_user_id,
            action=action,
            object_type=object_type,
            object_id=object_id,
            detail_json=json.dumps(detail, ensure_ascii=False),
        )
    )


@router.get("/stats", response_model=AdminStatsDTO)
def get_admin_stats(
    _auth: AuthContext = Depends(require_roles("EDITOR", "VERIFIER", "ADMIN")),
    db: Session = Depends(get_db),
) -> AdminStatsDTO:
    total_policies = db.execute(select(func.count(Policy.policy_id)).where(Policy.deleted_at.is_(None))).scalar_one()
    published_policies = db.execute(
        select(func.count(Policy.policy_id)).where(Policy.deleted_at.is_(None), Policy.status == "PUBLISHED")
    ).scalar_one()
    pending_verify = db.execute(
        select(func.count(PolicyVersion.policy_version_id)).where(PolicyVersion.status == "PENDING_VERIFY")
    ).scalar_one()
    draft_policies = db.execute(
        select(func.count(PolicyVersion.policy_version_id)).where(PolicyVersion.status == "DRAFT")
    ).scalar_one()
    pending_feedbacks = db.execute(
        select(func.count(Feedback.feedback_id)).where(Feedback.status != "RESOLVED")
    ).scalar_one()
    total_tool_calls = db.execute(select(func.count(ToolCallLog.tool_call_id))).scalar_one()
    total_conversations = db.execute(
        select(func.count(Conversation.conversation_id)).where(Conversation.deleted_at.is_(None))
    ).scalar_one()

    return AdminStatsDTO(
        total_policies=total_policies,
        published_policies=published_policies,
        pending_verify_policies=pending_verify,
        draft_policies=draft_policies,
        pending_feedbacks=pending_feedbacks,
        total_tool_calls=total_tool_calls,
        total_conversations=total_conversations,
    )


@router.get("/policies", response_model=list[PolicyDetailDTO])
def list_admin_policies(
    _auth: AuthContext = Depends(require_roles("EDITOR", "VERIFIER", "ADMIN")),
    db: Session = Depends(get_db),
) -> list[PolicyDetailDTO]:
    rows = (
        db.execute(
            select(Policy)
            .options(
                joinedload(Policy.department),
                joinedload(Policy.audiences),
                joinedload(Policy.versions),
            )
            .where(Policy.deleted_at.is_(None))
            .order_by(Policy.policy_id.desc())
        )
        .unique()
        .scalars()
        .all()
    )
    result: list[PolicyDetailDTO] = []
    for p in rows:
        latest = p.versions[0] if p.versions else None
        result.append(
            PolicyDetailDTO(
                policy_id=p.policy_id,
                matter_code=p.matter_code,
                matter_name=p.matter_name,
                title=p.title,
                summary=p.summary,
                department_name=p.department.name,
                authority_level=p.authority_level,
                status=p.status,
                audiences=[
                    PolicyAudienceDTO(
                        audience_type=a.audience_type,
                        audience_value=a.audience_value,
                        match_operator=a.match_operator,
                    )
                    for a in p.audiences
                ],
                latest_version=serialize_version(latest) if latest else None,
                department=serialize_department(p.department),
                versions=[serialize_version(v) for v in p.versions],
            )
        )
    return result


@router.post("/policies/drafts", response_model=PolicyDetailDTO, status_code=status.HTTP_201_CREATED)
def create_policy_draft(
    payload: AdminPolicyDraftCreate,
    auth: AuthContext = Depends(require_roles("EDITOR", "ADMIN")),
    db: Session = Depends(get_db),
) -> PolicyDetailDTO:
    """录入政策草稿或为既有政策新增版本（绝不覆盖历史已发布版本）。"""
    dept = db.get(Department, payload.publisher_department_id)
    if dept is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "DEPARTMENT_NOT_FOUND", "message": "发布部门不存在"},
        )

    if payload.policy_id is not None:
        policy = (
            db.execute(
                select(Policy).options(joinedload(Policy.versions)).where(Policy.policy_id == payload.policy_id)
            )
            .unique()
            .scalar_one_or_none()
        )
        if policy is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "POLICY_NOT_FOUND", "message": "政策主记录不存在"})
        if any(v.version_no == payload.version_no for v in policy.versions):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "DUPLICATE_VERSION", "message": f"版本号 {payload.version_no} 已存在，请使用新的版本号"},
            )
    else:
        policy = Policy(
            matter_code=payload.matter_code,
            matter_name=payload.matter_name,
            title=payload.title.strip(),
            summary=payload.summary.strip(),
            publisher_department_id=dept.department_id,
            authority_level=1,
            status="PENDING_VERIFY",
        )
        db.add(policy)
        db.flush()
        for level in payload.education_levels:
            if level.strip():
                db.add(
                    PolicyAudience(
                        policy_id=policy.policy_id,
                        audience_type="EDUCATION_LEVEL",
                        audience_value=level.strip(),
                    )
                )

    version = PolicyVersion(
        policy_id=policy.policy_id,
        version_no=payload.version_no.strip(),
        publish_date=payload.publish_date,
        expiry_status=payload.expiry_status,
        last_verified_at=None,
        conditions_text=payload.conditions_text.strip(),
        process_text=payload.process_text.strip(),
        materials_text=payload.materials_text.strip(),
        location_text=payload.location_text.strip(),
        deadline_text=payload.deadline_text.strip(),
        has_dynamic_deadline=payload.has_dynamic_deadline,
        official_url=payload.official_url.strip(),
        source_excerpt=payload.source_excerpt.strip(),
        keywords=payload.keywords.strip(),
        status="PENDING_VERIFY",
        created_by=auth.user_id,
    )
    db.add(version)
    db.flush()
    _write_audit(
        db,
        actor_user_id=auth.user_id,
        action="CREATE_POLICY_DRAFT",
        object_type="POLICY_VERSION",
        object_id=str(version.policy_version_id),
        detail={"policy_id": policy.policy_id, "title": policy.title, "version_no": version.version_no},
    )
    db.commit()

    loaded = (
        db.execute(
            select(Policy)
            .options(joinedload(Policy.department), joinedload(Policy.audiences), joinedload(Policy.versions))
            .where(Policy.policy_id == policy.policy_id)
        )
        .unique()
        .scalar_one()
    )
    return PolicyDetailDTO(
        policy_id=loaded.policy_id,
        matter_code=loaded.matter_code,
        matter_name=loaded.matter_name,
        title=loaded.title,
        summary=loaded.summary,
        department_name=loaded.department.name,
        authority_level=loaded.authority_level,
        status=loaded.status,
        audiences=[PolicyAudienceDTO(audience_type=a.audience_type, audience_value=a.audience_value) for a in loaded.audiences],
        latest_version=serialize_version(loaded.versions[0]) if loaded.versions else None,
        department=serialize_department(loaded.department),
        versions=[serialize_version(v) for v in loaded.versions],
    )


@router.post("/policies/{policy_id}/verify", response_model=PolicyDetailDTO)
def verify_policy_version(
    policy_id: int,
    payload: AdminVerifyRequest,
    auth: AuthContext = Depends(require_roles("VERIFIER", "ADMIN")),
    db: Session = Depends(get_db),
) -> PolicyDetailDTO:
    """记录双人核验结果：强制禁止录入员核验自己录入的政策版本。"""
    version = db.get(PolicyVersion, payload.policy_version_id)
    if version is None or version.policy_id != policy_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "POLICY_VERSION_NOT_FOUND", "message": "未找到对应的政策版本"},
        )

    # 核心工程与合规不变量：双人核验角色分离（录入人 ≠ 核验人）
    if version.created_by is not None and version.created_by == auth.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "SEPARATION_OF_DUTIES_VIOLATION",
                "message": "违反双人核验原则：录入员不能核验自己提交的政策草稿，请切换核验员账号复核",
            },
        )

    version.verified_by = auth.user_id
    version.verified_at = utcnow()
    version.verify_comment = payload.comment.strip()
    if payload.approved:
        version.last_verified_at = date.today()
        version.status = "VERIFIED"
    else:
        version.status = "REJECTED"

    _write_audit(
        db,
        actor_user_id=auth.user_id,
        action="VERIFY_POLICY_APPROVED" if payload.approved else "VERIFY_POLICY_REJECTED",
        object_type="POLICY_VERSION",
        object_id=str(version.policy_version_id),
        detail={"policy_id": policy_id, "version_no": version.version_no, "comment": version.verify_comment},
    )
    db.commit()

    loaded = (
        db.execute(
            select(Policy)
            .options(joinedload(Policy.department), joinedload(Policy.audiences), joinedload(Policy.versions))
            .where(Policy.policy_id == policy_id)
        )
        .unique()
        .scalar_one()
    )
    return PolicyDetailDTO(
        policy_id=loaded.policy_id,
        matter_code=loaded.matter_code,
        matter_name=loaded.matter_name,
        title=loaded.title,
        summary=loaded.summary,
        department_name=loaded.department.name,
        authority_level=loaded.authority_level,
        status=loaded.status,
        audiences=[PolicyAudienceDTO(audience_type=a.audience_type, audience_value=a.audience_value) for a in loaded.audiences],
        latest_version=serialize_version(loaded.versions[0]) if loaded.versions else None,
        department=serialize_department(loaded.department),
        versions=[serialize_version(v) for v in loaded.versions],
    )


@router.post("/policies/{policy_id}/publish", response_model=PolicyDetailDTO)
def publish_policy_version(
    policy_id: int,
    payload: AdminPublishRequest,
    auth: AuthContext = Depends(require_roles("VERIFIER", "ADMIN")),
    db: Session = Depends(get_db),
) -> PolicyDetailDTO:
    """发布已核验的政策版本：旧版本保留归档不覆盖，确保历史回答引用可追溯。"""
    version = db.get(PolicyVersion, payload.policy_version_id)
    if version is None or version.policy_id != policy_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "POLICY_VERSION_NOT_FOUND", "message": "未找到对应的政策版本"},
        )
    if version.verified_by is None or version.status not in {"VERIFIED", "PUBLISHED"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "UNVERIFIED_CANNOT_PUBLISH", "message": "该版本尚未完成双人核验，禁止直接发布"},
        )
    if version.created_by is not None and version.created_by == auth.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "SEPARATION_OF_DUTIES_VIOLATION", "message": "录入员不可直接发布本人创建的版本"},
        )

    policy = db.get(Policy, policy_id)
    assert policy is not None
    # 将此前已发布的旧版本标记为 ARCHIVED（只读留痕，绝不删除或修改其正文）
    older_versions = db.execute(
        select(PolicyVersion).where(
            PolicyVersion.policy_id == policy_id,
            PolicyVersion.policy_version_id != version.policy_version_id,
            PolicyVersion.status == "PUBLISHED",
        )
    ).scalars().all()
    for old_v in older_versions:
        old_v.status = "ARCHIVED"

    version.status = "PUBLISHED"
    if version.last_verified_at is None:
        version.last_verified_at = date.today()
    policy.status = "PUBLISHED"
    policy.updated_at = utcnow()

    _write_audit(
        db,
        actor_user_id=auth.user_id,
        action="PUBLISH_POLICY_VERSION",
        object_type="POLICY_VERSION",
        object_id=str(version.policy_version_id),
        detail={"policy_id": policy_id, "version_no": version.version_no, "archived_old": [v.version_no for v in older_versions]},
    )
    db.commit()

    loaded = (
        db.execute(
            select(Policy)
            .options(joinedload(Policy.department), joinedload(Policy.audiences), joinedload(Policy.versions))
            .where(Policy.policy_id == policy_id)
        )
        .unique()
        .scalar_one()
    )
    return PolicyDetailDTO(
        policy_id=loaded.policy_id,
        matter_code=loaded.matter_code,
        matter_name=loaded.matter_name,
        title=loaded.title,
        summary=loaded.summary,
        department_name=loaded.department.name,
        authority_level=loaded.authority_level,
        status=loaded.status,
        audiences=[PolicyAudienceDTO(audience_type=a.audience_type, audience_value=a.audience_value) for a in loaded.audiences],
        latest_version=serialize_version(version),
        department=serialize_department(loaded.department),
        versions=[serialize_version(v) for v in loaded.versions],
    )


@router.post("/policies/{policy_id}/offline", response_model=PolicyDetailDTO)
def offline_policy(
    policy_id: int,
    auth: AuthContext = Depends(require_roles("VERIFIER", "ADMIN")),
    db: Session = Depends(get_db),
) -> PolicyDetailDTO:
    policy = (
        db.execute(
            select(Policy)
            .options(joinedload(Policy.department), joinedload(Policy.audiences), joinedload(Policy.versions))
            .where(Policy.policy_id == policy_id)
        )
        .unique()
        .scalar_one_or_none()
    )
    if policy is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "POLICY_NOT_FOUND", "message": "政策不存在"})
    policy.status = "OFFLINE"
    policy.updated_at = utcnow()
    _write_audit(db, auth.user_id, "OFFLINE_POLICY", "POLICY", str(policy_id), {"title": policy.title})
    db.commit()
    return PolicyDetailDTO(
        policy_id=policy.policy_id,
        matter_code=policy.matter_code,
        matter_name=policy.matter_name,
        title=policy.title,
        summary=policy.summary,
        department_name=policy.department.name,
        authority_level=policy.authority_level,
        status=policy.status,
        audiences=[PolicyAudienceDTO(audience_type=a.audience_type, audience_value=a.audience_value) for a in policy.audiences],
        latest_version=serialize_version(policy.versions[0]) if policy.versions else None,
        department=serialize_department(policy.department),
        versions=[serialize_version(v) for v in policy.versions],
    )


@router.get("/feedbacks", response_model=list[FeedbackDTO])
def list_all_feedbacks(
    _auth: AuthContext = Depends(require_roles("EDITOR", "VERIFIER", "ADMIN")),
    db: Session = Depends(get_db),
) -> list[FeedbackDTO]:
    rows = db.execute(select(Feedback).order_by(Feedback.created_at.desc())).scalars().all()
    user_ids = {r.user_id for r in rows}
    user_map = {}
    if user_ids:
        for u in db.execute(select(User).where(User.user_id.in_(user_ids))).scalars().all():
            user_map[u.user_id] = u.display_name
    return [
        FeedbackDTO(
            feedback_id=r.feedback_id,
            user_id=r.user_id,
            user_name=user_map.get(r.user_id, f"用户#{r.user_id}"),
            message_id=r.message_id,
            reason_code=r.reason_code,
            description=r.description,
            status=r.status,
            handler_id=r.handler_id,
            handled_note=r.handled_note,
            created_at=r.created_at,
            updated_at=r.updated_at,
        )
        for r in rows
    ]


@router.patch("/feedbacks/{feedback_id}", response_model=FeedbackDTO)
def handle_feedback(
    feedback_id: int,
    payload: FeedbackHandleRequest,
    auth: AuthContext = Depends(require_roles("VERIFIER", "ADMIN")),
    db: Session = Depends(get_db),
) -> FeedbackDTO:
    fb = db.get(Feedback, feedback_id)
    if fb is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "FEEDBACK_NOT_FOUND", "message": "反馈不存在"})
    fb.status = payload.status
    fb.handler_id = auth.user_id
    fb.handled_note = payload.handled_note.strip()
    fb.updated_at = utcnow()
    _write_audit(db, auth.user_id, "HANDLE_FEEDBACK", "FEEDBACK", str(feedback_id), {"status": fb.status, "note": fb.handled_note})
    db.commit()
    db.refresh(fb)
    u = db.get(User, fb.user_id)
    return FeedbackDTO(
        feedback_id=fb.feedback_id,
        user_id=fb.user_id,
        user_name=u.display_name if u else "",
        message_id=fb.message_id,
        reason_code=fb.reason_code,
        description=fb.description,
        status=fb.status,
        handler_id=fb.handler_id,
        handled_note=fb.handled_note,
        created_at=fb.created_at,
        updated_at=fb.updated_at,
    )


@router.get("/audit-logs", response_model=list[AuditLogDTO])
def list_audit_logs(
    _auth: AuthContext = Depends(require_roles("EDITOR", "VERIFIER", "ADMIN")),
    db: Session = Depends(get_db),
) -> list[AuditLogDTO]:
    rows = db.execute(select(AuditLog).order_by(AuditLog.audit_id.desc()).limit(50)).scalars().all()
    actor_ids = {r.actor_user_id for r in rows if r.actor_user_id}
    actor_map = {}
    if actor_ids:
        for u in db.execute(select(User).where(User.user_id.in_(actor_ids))).scalars().all():
            actor_map[u.user_id] = u.display_name
    return [
        AuditLogDTO(
            audit_id=r.audit_id,
            actor_name=actor_map.get(r.actor_user_id, "系统") if r.actor_user_id else "系统",
            action=r.action,
            object_type=r.object_type,
            object_id=r.object_id,
            detail_json=r.detail_json,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.get("/tool-logs", response_model=list[ToolTraceDTO])
def list_tool_logs(
    _auth: AuthContext = Depends(require_roles("EDITOR", "VERIFIER", "ADMIN")),
    db: Session = Depends(get_db),
) -> list[ToolTraceDTO]:
    rows = db.execute(select(ToolCallLog).order_by(ToolCallLog.tool_call_id.desc()).limit(50)).scalars().all()
    return [
        ToolTraceDTO(
            tool_name=r.tool_name,
            request_summary=json.loads(r.request_json) if r.request_json else {},
            result_code=r.result_code,
            result_summary=r.result_summary,
            policy_version_id=r.policy_version_id,
            latency_ms=r.latency_ms,
        )
        for r in rows
    ]
