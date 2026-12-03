"""认证与演示身份切换路由。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.auth import AuthContext, create_access_token, get_current_auth, verify_password
from app.database import get_db
from app.models import User, UserRole
from app.schemas import (
    DemoAccountDTO,
    DemoSwitchRequest,
    LoginRequest,
    LoginResponse,
    UserProfileDTO,
    UserSummaryDTO,
)

router = APIRouter(prefix="/auth", tags=["auth"])

_DEMO_META = {
    "student_lin": ("本科生", "大三 · 计算机科学与技术 · 旗山校区"),
    "student_chen": ("研究生", "研一 · 软件工程 · 旗山校区（用于演示本研规则差异）"),
    "editor_wang": ("政策录入员", "可新建/修订政策草稿，不能审核自己录入的草稿"),
    "verifier_zhang": ("政策核验员", "可执行双人核验、发布版本与处理用户反馈"),
    "admin_fzu": ("系统管理员", "全权限视图与系统审计"),
}


def serialize_user(user: User, role_codes: set[str]) -> UserSummaryDTO:
    profile_dto = None
    if user.profile is not None:
        profile_dto = UserProfileDTO(
            education_level=user.profile.education_level,
            grade=user.profile.grade,
            major=user.profile.major,
            campus=user.profile.campus,
            consent_version=user.profile.consent_version,
            updated_at=user.profile.updated_at,
        )
    return UserSummaryDTO(
        user_id=user.user_id,
        account=user.account,
        display_name=user.display_name,
        roles=sorted(role_codes),
        profile=profile_dto,
    )


@router.get("/demo-accounts", response_model=list[DemoAccountDTO])
def list_demo_accounts(db: Session = Depends(get_db)) -> list[DemoAccountDTO]:
    """返回演示账号列表，便于发布会现场快速切换角色体验。"""
    users = (
        db.execute(
            select(User)
            .options(joinedload(User.roles).joinedload(UserRole.role))
            .where(User.deleted_at.is_(None), User.status == "ACTIVE")
            .order_by(User.user_id)
        )
        .unique()
        .scalars()
        .all()
    )
    items: list[DemoAccountDTO] = []
    for u in users:
        if u.account not in _DEMO_META:
            continue
        role_codes = sorted({ur.role.role_code for ur in u.roles if ur.role})
        role_label, summary = _DEMO_META[u.account]
        items.append(
            DemoAccountDTO(
                account=u.account,
                display_name=u.display_name,
                roles=role_codes,
                role_label=role_label,
                summary=summary,
            )
        )
    return items


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> LoginResponse:
    """账号密码登录，签发 Bearer Token。"""
    user = (
        db.execute(
            select(User)
            .options(joinedload(User.roles).joinedload(UserRole.role), joinedload(User.profile))
            .where(User.account == payload.account, User.deleted_at.is_(None), User.status == "ACTIVE")
        )
        .unique()
        .scalar_one_or_none()
    )
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_CREDENTIALS", "message": "账号或密码错误"},
        )
    role_codes = {ur.role.role_code for ur in user.roles if ur.role}
    token = create_access_token(user.user_id, user.account, sorted(role_codes))
    return LoginResponse(access_token=token, user=serialize_user(user, role_codes))


@router.post("/demo-switch", response_model=LoginResponse)
def demo_switch(payload: DemoSwitchRequest, db: Session = Depends(get_db)) -> LoginResponse:
    """演示环境快捷切换预置角色账号（仅限内置演示账号）。"""
    if payload.account not in _DEMO_META:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "DEMO_ACCOUNT_NOT_FOUND", "message": "未找到该演示账号"},
        )
    user = (
        db.execute(
            select(User)
            .options(joinedload(User.roles).joinedload(UserRole.role), joinedload(User.profile))
            .where(User.account == payload.account, User.deleted_at.is_(None), User.status == "ACTIVE")
        )
        .unique()
        .scalar_one_or_none()
    )
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "DEMO_ACCOUNT_NOT_FOUND", "message": "演示账号未初始化"},
        )
    role_codes = {ur.role.role_code for ur in user.roles if ur.role}
    token = create_access_token(user.user_id, user.account, sorted(role_codes))
    return LoginResponse(access_token=token, user=serialize_user(user, role_codes))


@router.get("/me", response_model=UserSummaryDTO)
def get_me(auth: AuthContext = Depends(get_current_auth)) -> UserSummaryDTO:
    """获取当前登录用户信息与办事画像。"""
    return serialize_user(auth.user, auth.role_codes)
