"""个人办事画像路由（本人隔离读写与清除）。"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth import AuthContext, get_current_auth
from app.database import get_db
from app.models import UserProfile, utcnow
from app.schemas import UserProfileDTO, UserProfilePatch

router = APIRouter(prefix="/me", tags=["profile"])


@router.get("/profile", response_model=UserProfileDTO)
def get_my_profile(auth: AuthContext = Depends(get_current_auth)) -> UserProfileDTO:
    profile = auth.user.profile
    if profile is None:
        return UserProfileDTO()
    return UserProfileDTO(
        education_level=profile.education_level,
        grade=profile.grade,
        major=profile.major,
        campus=profile.campus,
        consent_version=profile.consent_version,
        updated_at=profile.updated_at,
    )


@router.patch("/profile", response_model=UserProfileDTO)
def update_my_profile(
    payload: UserProfilePatch,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> UserProfileDTO:
    profile = db.get(UserProfile, auth.user_id)
    if profile is None:
        profile = UserProfile(user_id=auth.user_id, consent_version="v1.0")
        db.add(profile)
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(profile, key, value.strip() if isinstance(value, str) and value.strip() else None)
    profile.updated_at = utcnow()
    db.commit()
    db.refresh(profile)
    return UserProfileDTO(
        education_level=profile.education_level,
        grade=profile.grade,
        major=profile.major,
        campus=profile.campus,
        consent_version=profile.consent_version,
        updated_at=profile.updated_at,
    )


@router.delete("/profile", response_model=UserProfileDTO)
def clear_my_profile(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> UserProfileDTO:
    """清除个人办事画像，保障用户数据自主权。"""
    profile = db.get(UserProfile, auth.user_id)
    if profile is not None:
        profile.education_level = None
        profile.grade = None
        profile.major = None
        profile.campus = None
        profile.updated_at = utcnow()
        db.commit()
        db.refresh(profile)
    return UserProfileDTO(updated_at=profile.updated_at if profile else None)
