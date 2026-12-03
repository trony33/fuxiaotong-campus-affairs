"""材料清单、站内提醒、收藏与问题反馈路由（严格按 user_id 隔离）。"""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.agent.tools import ControlledToolRegistry
from app.auth import AuthContext, get_current_auth
from app.database import get_db
from app.models import Checklist, ChecklistItem, Favorite, Feedback, Policy, Reminder, utcnow
from app.schemas import (
    ChecklistCreateRequest,
    ChecklistDTO,
    ChecklistItemDTO,
    ChecklistItemPatch,
    FavoriteCreateRequest,
    FavoriteDTO,
    FeedbackCreateRequest,
    FeedbackDTO,
    ReminderCreateRequest,
    ReminderDTO,
    ReminderPatchRequest,
)

router = APIRouter(tags=["tasks"])


def _serialize_checklist(cl: Checklist) -> ChecklistDTO:
    return ChecklistDTO(
        checklist_id=cl.checklist_id,
        policy_id=cl.policy_id,
        title=cl.title,
        source_note=cl.source_note,
        status=cl.status,
        created_at=cl.created_at,
        items=[
            ChecklistItemDTO(
                item_id=item.item_id,
                item_order=item.item_order,
                content=item.content,
                required_flag=item.required_flag,
                completed=item.completed,
                note=item.note,
            )
            for item in cl.items
        ],
    )


@router.get("/checklists", response_model=list[ChecklistDTO])
def list_checklists(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[ChecklistDTO]:
    rows = (
        db.execute(
            select(Checklist)
            .options(joinedload(Checklist.items))
            .where(Checklist.user_id == auth.user_id, Checklist.deleted_at.is_(None))
            .order_by(Checklist.created_at.desc())
        )
        .unique()
        .scalars()
        .all()
    )
    return [_serialize_checklist(r) for r in rows]


@router.post("/checklists", response_model=ChecklistDTO, status_code=status.HTTP_201_CREATED)
def create_checklist(
    payload: ChecklistCreateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ChecklistDTO:
    items = [item.strip() for item in payload.items if item.strip()]
    if not items and payload.policy_id is not None:
        policy = (
            db.execute(
                select(Policy).options(joinedload(Policy.versions)).where(Policy.policy_id == payload.policy_id)
            )
            .unique()
            .scalar_one_or_none()
        )
        if policy and policy.versions:
            published = [v for v in policy.versions if v.status == "PUBLISHED"]
            ver = published[0] if published else policy.versions[0]
            items = [line.strip(" -•·0123456789.、") for line in ver.materials_text.splitlines() if line.strip()]
    if not items:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "EMPTY_CHECKLIST_ITEMS", "message": "材料清单至少包含一项准备内容"},
        )

    registry = ControlledToolRegistry(db=db, user_id=auth.user_id)
    cl = registry.create_checklist_confirmed(
        title=payload.title.strip(),
        items=items,
        policy_id=payload.policy_id,
        source_note=payload.source_note,
    )
    db.commit()
    cl_loaded = (
        db.execute(
            select(Checklist).options(joinedload(Checklist.items)).where(Checklist.checklist_id == cl.checklist_id)
        )
        .unique()
        .scalar_one()
    )
    return _serialize_checklist(cl_loaded)


@router.patch("/checklists/{checklist_id}/items/{item_id}", response_model=ChecklistDTO)
def update_checklist_item(
    checklist_id: int,
    item_id: int,
    payload: ChecklistItemPatch,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ChecklistDTO:
    cl = (
        db.execute(
            select(Checklist)
            .options(joinedload(Checklist.items))
            .where(Checklist.checklist_id == checklist_id, Checklist.deleted_at.is_(None))
        )
        .unique()
        .scalar_one_or_none()
    )
    if cl is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "CHECKLIST_NOT_FOUND", "message": "材料清单不存在"},
        )
    if cl.user_id != auth.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "FORBIDDEN_RESOURCE", "message": "只能修改本人创建的材料清单"},
        )
    target = next((it for it in cl.items if it.item_id == item_id), None)
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "CHECKLIST_ITEM_NOT_FOUND", "message": "清单条目不存在"},
        )
    if payload.completed is not None:
        target.completed = payload.completed
    if payload.note is not None:
        target.note = payload.note.strip()
    target.updated_at = utcnow()
    cl.updated_at = utcnow()
    db.commit()
    db.refresh(cl)
    return _serialize_checklist(cl)


@router.delete("/checklists/{checklist_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_checklist(
    checklist_id: int,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> None:
    cl = db.get(Checklist, checklist_id)
    if cl is None or cl.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "CHECKLIST_NOT_FOUND", "message": "清单不存在"})
    if cl.user_id != auth.user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail={"code": "FORBIDDEN_RESOURCE", "message": "无权删除他人清单"})
    cl.deleted_at = utcnow()
    db.commit()


@router.get("/checklists/{checklist_id}/export", response_class=PlainTextResponse)
def export_checklist_markdown(
    checklist_id: int,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> PlainTextResponse:
    """导出个人材料清单为 Markdown 办事核对单。"""
    cl = (
        db.execute(
            select(Checklist)
            .options(joinedload(Checklist.items))
            .where(Checklist.checklist_id == checklist_id, Checklist.deleted_at.is_(None))
        )
        .unique()
        .scalar_one_or_none()
    )
    if cl is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "CHECKLIST_NOT_FOUND", "message": "清单不存在"})
    if cl.user_id != auth.user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail={"code": "FORBIDDEN_RESOURCE", "message": "无权导出他人清单"})

    done_count = sum(1 for i in cl.items if i.completed)
    lines = [
        f"# {cl.title}",
        "",
        f"- 来源说明：{cl.source_note}",
        f"- 准备进度：{done_count}/{len(cl.items)} 项已完成",
        "- 声明：本清单仅作为个人办事准备辅助，不代表学校正式审批提交。",
        "",
        "## 材料准备项",
        "",
    ]
    for item in cl.items:
        mark = "x" if item.completed else " "
        note_suffix = f"（备注：{item.note}）" if item.note else ""
        lines.append(f"- [{mark}] {item.content}{note_suffix}")
    return PlainTextResponse("\n".join(lines), media_type="text/markdown; charset=utf-8")


# ---------------- 提醒中心 ----------------


def _serialize_reminder(rem: Reminder) -> ReminderDTO:
    return ReminderDTO(
        reminder_id=rem.reminder_id,
        policy_id=rem.policy_id,
        title=rem.title,
        remind_at=rem.remind_at,
        channel=rem.channel,
        status=rem.status,
        idempotency_key=rem.idempotency_key,
        note=rem.note,
        created_at=rem.created_at,
    )


@router.get("/reminders", response_model=list[ReminderDTO])
def list_reminders(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[ReminderDTO]:
    rows = db.execute(
        select(Reminder).where(Reminder.user_id == auth.user_id).order_by(Reminder.remind_at.asc())
    ).scalars().all()
    return [_serialize_reminder(r) for r in rows]


@router.post("/reminders", response_model=ReminderDTO, status_code=status.HTTP_201_CREATED)
def create_reminder(
    payload: ReminderCreateRequest,
    response: Response,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ReminderDTO:
    remind_at = payload.remind_at if payload.remind_at.tzinfo else payload.remind_at.replace(tzinfo=timezone.utc)
    if remind_at <= datetime.now(timezone.utc):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_REMIND_TIME", "message": "提醒时间必须晚于当前时间"},
        )
    idem_key = payload.idempotency_key
    if not idem_key:
        raw = f"{auth.user_id}:{payload.title.strip()}:{remind_at.isoformat()}"
        idem_key = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]

    registry = ControlledToolRegistry(db=db, user_id=auth.user_id)
    rem, created = registry.create_reminder_confirmed(
        title=payload.title.strip(),
        remind_at=remind_at,
        idempotency_key=idem_key,
        policy_id=payload.policy_id,
        channel=payload.channel,
        note=payload.note.strip(),
    )
    db.commit()
    db.refresh(rem)
    if not created:
        response.status_code = status.HTTP_200_OK
    return _serialize_reminder(rem)


@router.patch("/reminders/{reminder_id}", response_model=ReminderDTO)
def update_reminder(
    reminder_id: int,
    payload: ReminderPatchRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ReminderDTO:
    rem = db.get(Reminder, reminder_id)
    if rem is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "REMINDER_NOT_FOUND", "message": "提醒不存在"})
    if rem.user_id != auth.user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail={"code": "FORBIDDEN_RESOURCE", "message": "无权修改他人提醒"})
    if payload.status is not None:
        rem.status = payload.status
    if payload.title is not None:
        rem.title = payload.title.strip()
    if payload.remind_at is not None:
        remind_at = payload.remind_at if payload.remind_at.tzinfo else payload.remind_at.replace(tzinfo=timezone.utc)
        rem.remind_at = remind_at
    rem.updated_at = utcnow()
    db.commit()
    db.refresh(rem)
    return _serialize_reminder(rem)


@router.delete("/reminders/{reminder_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_reminder(
    reminder_id: int,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> None:
    rem = db.get(Reminder, reminder_id)
    if rem is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "REMINDER_NOT_FOUND", "message": "提醒不存在"})
    if rem.user_id != auth.user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail={"code": "FORBIDDEN_RESOURCE", "message": "无权删除他人提醒"})
    db.delete(rem)
    db.commit()


# ---------------- 收藏 ----------------


@router.get("/favorites", response_model=list[FavoriteDTO])
def list_favorites(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[FavoriteDTO]:
    favs = db.execute(
        select(Favorite).where(Favorite.user_id == auth.user_id).order_by(Favorite.created_at.desc())
    ).scalars().all()
    policy_ids = [f.target_id for f in favs if f.target_type == "POLICY"]
    policy_map: dict[int, Policy] = {}
    if policy_ids:
        for p in db.execute(select(Policy).where(Policy.policy_id.in_(policy_ids))).scalars().all():
            policy_map[p.policy_id] = p

    return [
        FavoriteDTO(
            favorite_id=f.favorite_id,
            target_type=f.target_type,
            target_id=f.target_id,
            policy_title=policy_map[f.target_id].title if f.target_id in policy_map else "",
            matter_name=policy_map[f.target_id].matter_name if f.target_id in policy_map else "",
            created_at=f.created_at,
        )
        for f in favs
    ]


@router.post("/favorites", response_model=FavoriteDTO, status_code=status.HTTP_201_CREATED)
def add_favorite(
    payload: FavoriteCreateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> FavoriteDTO:
    existing = db.execute(
        select(Favorite).where(
            Favorite.user_id == auth.user_id,
            Favorite.target_type == payload.target_type,
            Favorite.target_id == payload.target_id,
        )
    ).scalar_one_or_none()
    policy = db.get(Policy, payload.target_id) if payload.target_type == "POLICY" else None
    if payload.target_type == "POLICY" and policy is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "POLICY_NOT_FOUND", "message": "收藏的政策不存在"})
    if existing is None:
        existing = Favorite(
            user_id=auth.user_id,
            target_type=payload.target_type,
            target_id=payload.target_id,
        )
        db.add(existing)
        db.commit()
        db.refresh(existing)
    return FavoriteDTO(
        favorite_id=existing.favorite_id,
        target_type=existing.target_type,
        target_id=existing.target_id,
        policy_title=policy.title if policy else "",
        matter_name=policy.matter_name if policy else "",
        created_at=existing.created_at,
    )


@router.delete("/favorites/{target_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_favorite(
    target_id: int,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> None:
    fav = db.execute(
        select(Favorite).where(
            Favorite.user_id == auth.user_id,
            Favorite.target_type == "POLICY",
            Favorite.target_id == target_id,
        )
    ).scalar_one_or_none()
    if fav is not None:
        db.delete(fav)
        db.commit()


# ---------------- 反馈 ----------------


@router.get("/feedback", response_model=list[FeedbackDTO])
def list_my_feedback(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[FeedbackDTO]:
    rows = db.execute(
        select(Feedback).where(Feedback.user_id == auth.user_id).order_by(Feedback.created_at.desc())
    ).scalars().all()
    return [
        FeedbackDTO(
            feedback_id=r.feedback_id,
            user_id=r.user_id,
            user_name=auth.user.display_name,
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


@router.post("/feedback", response_model=FeedbackDTO, status_code=status.HTTP_201_CREATED)
def submit_feedback(
    payload: FeedbackCreateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> FeedbackDTO:
    registry = ControlledToolRegistry(db=db, user_id=auth.user_id)
    fb = registry.submit_feedback(
        reason_code=payload.reason_code,
        description=payload.description.strip(),
        message_id=payload.message_id,
    )
    db.commit()
    db.refresh(fb)
    return FeedbackDTO(
        feedback_id=fb.feedback_id,
        user_id=fb.user_id,
        user_name=auth.user.display_name,
        message_id=fb.message_id,
        reason_code=fb.reason_code,
        description=fb.description,
        status=fb.status,
        handler_id=fb.handler_id,
        handled_note=fb.handled_note,
        created_at=fb.created_at,
        updated_at=fb.updated_at,
    )
