"""认证与演示身份切换路由。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.auth import AuthContext, create_access_token, get_current_auth, hash_password, verify_password
from app.database import get_db
from app.models import Role, User, UserProfile, UserRole
from app.schemas import (
    DemoAccountDTO,
    DemoSwitchRequest,
    LoginRequest,
    LoginResponse,
    RegisterRequest,
    UserProfileDTO,
    UserSummaryDTO,
)

router = APIRouter(prefix="/auth", tags=["auth"])

# 仅允许低权限普通学生访客账号免密试用；所有管理/录入/核验账号严格禁止免密切换
_GUEST_DEMO_META = {
    "student_lin": ("本科生访客", "大三 · 计算机科学与技术 · 旗山校区"),
    "student_chen": ("研究生访客", "研一 · 软件工程 · 旗山校区"),
}
_PRIVILEGED_ROLES = {"EDITOR", "VERIFIER", "ADMIN"}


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
    """仅返回低权限学生访客体验账号，绝不暴露管理/录入/核验账号。"""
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
        if u.account not in _GUEST_DEMO_META:
            continue
        role_codes = sorted({ur.role.role_code for ur in u.roles if ur.role})
        if _PRIVILEGED_ROLES.intersection(role_codes):
            continue
        role_label, summary = _GUEST_DEMO_META[u.account]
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


@router.post("/register", response_model=LoginResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> LoginResponse:
    """新同学自主注册个人账号，默认授予 STUDENT 角色并按 user_id 隔离个人数据。"""
    clean_account = payload.account.strip()
    existing = db.execute(select(User).where(User.account == clean_account)).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "ACCOUNT_ALREADY_EXISTS", "message": "该学号/账号已被注册，请直接登录或更换账号"},
        )

    student_role = db.execute(select(Role).where(Role.role_code == "STUDENT")).scalar_one_or_none()
    if student_role is None:
        student_role = Role(role_code="STUDENT", role_name="在校学生")
        db.add(student_role)
        db.flush()

    user = User(
        account=clean_account,
        display_name=payload.display_name.strip(),
        password_hash=hash_password(payload.password),
        status="ACTIVE",
    )
    db.add(user)
    db.flush()

    profile = UserProfile(
        user_id=user.user_id,
        education_level=(payload.education_level or "").strip() or None,
        grade=(payload.grade or "").strip() or None,
        major=(payload.major or "").strip() or None,
        campus=(payload.campus or "").strip() or None,
        consent_version="v1.0",
    )
    db.add(profile)
    db.add(UserRole(user_id=user.user_id, role_id=student_role.role_id))
    db.commit()

    loaded = (
        db.execute(
            select(User)
            .options(joinedload(User.roles).joinedload(UserRole.role), joinedload(User.profile))
            .where(User.user_id == user.user_id)
        )
        .unique()
        .scalar_one()
    )
    role_codes = {ur.role.role_code for ur in loaded.roles if ur.role}
    token = create_access_token(loaded.user_id, loaded.account, sorted(role_codes))
    return LoginResponse(access_token=token, user=serialize_user(loaded, role_codes))


@router.post("/demo-switch", response_model=LoginResponse)
def demo_switch(payload: DemoSwitchRequest, db: Session = Depends(get_db)) -> LoginResponse:
    """访客免登录体验入口：严格禁止切换任何管理/录入/核验高权限账号。"""
    if payload.account not in _GUEST_DEMO_META:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "FORBIDDEN_PRIVILEGED_SWITCH",
                "message": "管理与运营账号禁止免密切换，请使用账号和密码登录",
            },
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
            detail={"code": "DEMO_ACCOUNT_NOT_FOUND", "message": "访客账号未初始化"},
        )
    role_codes = {ur.role.role_code for ur in user.roles if ur.role}
    if _PRIVILEGED_ROLES.intersection(role_codes):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "FORBIDDEN_PRIVILEGED_SWITCH",
                "message": "高权限账号必须使用密码登录",
            },
        )
    token = create_access_token(user.user_id, user.account, sorted(role_codes))
    return LoginResponse(access_token=token, user=serialize_user(user, role_codes))


@router.get("/me", response_model=UserSummaryDTO)
def get_me(auth: AuthContext = Depends(get_current_auth)) -> UserSummaryDTO:
    """获取当前登录用户信息与办事画像。"""
    return serialize_user(auth.user, auth.role_codes)
