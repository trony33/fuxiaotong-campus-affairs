"""政策知识库与已核验部门查询路由。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.auth import AuthContext, get_current_auth
from app.database import get_db
from app.models import Department, Favorite, Policy, PolicyVersion
from app.schemas import (
    DepartmentDTO,
    PolicyAudienceDTO,
    PolicyDetailDTO,
    PolicySummaryDTO,
    PolicyVersionDTO,
)

router = APIRouter(tags=["policies"])


def serialize_version(pv: PolicyVersion) -> PolicyVersionDTO:
    return PolicyVersionDTO(
        policy_version_id=pv.policy_version_id,
        policy_id=pv.policy_id,
        version_no=pv.version_no,
        publish_date=pv.publish_date,
        expiry_status=pv.expiry_status,
        last_verified_at=pv.last_verified_at,
        conditions_text=pv.conditions_text,
        process_text=pv.process_text,
        materials_text=pv.materials_text,
        location_text=pv.location_text,
        deadline_text=pv.deadline_text,
        has_dynamic_deadline=pv.has_dynamic_deadline,
        official_url=pv.official_url,
        source_excerpt=pv.source_excerpt,
        keywords=pv.keywords,
        status=pv.status,
        created_by=pv.created_by,
        verified_by=pv.verified_by,
        verified_at=pv.verified_at,
        verify_comment=pv.verify_comment,
        created_at=pv.created_at,
    )


def serialize_department(dept: Department) -> DepartmentDTO:
    return DepartmentDTO(
        department_id=dept.department_id,
        name=dept.name,
        phone=dept.phone,
        office_location=dept.office_location,
        official_url=dept.official_url,
        service_hours=dept.service_hours,
        verified_at=dept.verified_at,
        status=dept.status,
    )


def _matches_user_profile(policy: Policy, user_level: str | None) -> bool:
    edu_values = [a.audience_value for a in policy.audiences if a.audience_type == "EDUCATION_LEVEL"]
    if not edu_values or not user_level:
        return True
    return user_level in edu_values


@router.get("/policies", response_model=list[PolicySummaryDTO])
def list_policies(
    matter: str | None = Query(default=None, description="事务分类：LEAVE / SCHOLARSHIP / ACADEMIC"),
    q: str | None = Query(default=None, description="搜索关键词"),
    include_unverified: bool = Query(default=True, description="是否展示待核验条目（界面标红提醒不可作依据）"),
    only_profile_match: bool = Query(default=False, description="仅显示匹配当前画像学历的政策"),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[PolicySummaryDTO]:
    stmt = (
        select(Policy)
        .options(
            joinedload(Policy.department),
            joinedload(Policy.audiences),
            joinedload(Policy.versions),
        )
        .where(Policy.deleted_at.is_(None), Policy.status != "OFFLINE")
        .order_by(Policy.authority_level, Policy.policy_id)
    )
    if matter and matter.upper() != "ALL":
        stmt = stmt.where(Policy.matter_code == matter.upper())
    if not include_unverified:
        stmt = stmt.where(Policy.status == "PUBLISHED")

    policies = db.execute(stmt).unique().scalars().all()
    fav_ids = set(
        db.execute(
            select(Favorite.target_id).where(Favorite.user_id == auth.user_id, Favorite.target_type == "POLICY")
        ).scalars().all()
    )
    user_level = auth.user.profile.education_level if auth.user.profile else None
    keyword = (q or "").strip().lower()

    results: list[PolicySummaryDTO] = []
    for p in policies:
        published_versions = [v for v in p.versions if v.status == "PUBLISHED"]
        latest = published_versions[0] if published_versions else (p.versions[0] if p.versions else None)
        matches = _matches_user_profile(p, user_level)
        if only_profile_match and not matches:
            continue
        if keyword:
            blob = " ".join([
                p.title,
                p.matter_name,
                p.summary,
                p.department.name,
                latest.keywords if latest else "",
                latest.conditions_text if latest else "",
                latest.process_text if latest else "",
            ]).lower()
            if keyword not in blob:
                continue

        results.append(
            PolicySummaryDTO(
                policy_id=p.policy_id,
                matter_code=p.matter_code,
                matter_name=p.matter_name,
                title=p.title,
                summary=p.summary,
                department_name=p.department.name,
                authority_level=p.authority_level,
                status=p.status,
                is_favorited=p.policy_id in fav_ids,
                matches_profile=matches,
                audiences=[
                    PolicyAudienceDTO(
                        audience_type=a.audience_type,
                        audience_value=a.audience_value,
                        match_operator=a.match_operator,
                    )
                    for a in p.audiences
                ],
                latest_version=serialize_version(latest) if latest else None,
            )
        )
    return results


@router.get("/policies/{policy_id}", response_model=PolicyDetailDTO)
def get_policy_detail(
    policy_id: int,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> PolicyDetailDTO:
    stmt = (
        select(Policy)
        .options(
            joinedload(Policy.department),
            joinedload(Policy.audiences),
            joinedload(Policy.versions),
        )
        .where(Policy.policy_id == policy_id, Policy.deleted_at.is_(None))
    )
    policy = db.execute(stmt).unique().scalar_one_or_none()
    if policy is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "POLICY_NOT_FOUND", "message": "未找到该政策记录"},
        )
    is_fav = (
        db.execute(
            select(Favorite.favorite_id).where(
                Favorite.user_id == auth.user_id,
                Favorite.target_type == "POLICY",
                Favorite.target_id == policy_id,
            )
        ).scalar_one_or_none()
        is not None
    )
    user_level = auth.user.profile.education_level if auth.user.profile else None
    published_versions = [v for v in policy.versions if v.status == "PUBLISHED"]
    latest = published_versions[0] if published_versions else (policy.versions[0] if policy.versions else None)

    return PolicyDetailDTO(
        policy_id=policy.policy_id,
        matter_code=policy.matter_code,
        matter_name=policy.matter_name,
        title=policy.title,
        summary=policy.summary,
        department_name=policy.department.name,
        authority_level=policy.authority_level,
        status=policy.status,
        is_favorited=is_fav,
        matches_profile=_matches_user_profile(policy, user_level),
        audiences=[
            PolicyAudienceDTO(
                audience_type=a.audience_type,
                audience_value=a.audience_value,
                match_operator=a.match_operator,
            )
            for a in policy.audiences
        ],
        latest_version=serialize_version(latest) if latest else None,
        department=serialize_department(policy.department),
        versions=[serialize_version(v) for v in policy.versions],
    )


@router.get("/departments", response_model=list[DepartmentDTO])
def list_departments(
    _auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[DepartmentDTO]:
    """返回已核验的学校负责部门联系信息。"""
    depts = db.execute(select(Department).where(Department.status == "VERIFIED").order_by(Department.department_id)).scalars().all()
    return [serialize_department(d) for d in depts]
