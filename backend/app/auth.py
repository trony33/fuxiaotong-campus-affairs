"""身份认证（PBKDF2 密码哈希 + HMAC-SHA256 令牌）与 RBAC 权限依赖。"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.database import get_db
from app.models import User, UserRole


@dataclass(slots=True)
class AuthContext:
    """已鉴权用户上下文。"""

    user: User
    role_codes: set[str]

    @property
    def user_id(self) -> int:
        return self.user.user_id

    def has_any_role(self, *codes: str) -> bool:
        return bool(self.role_codes.intersection(codes))


def hash_password(password: str) -> str:
    """使用 PBKDF2-HMAC-SHA256 对密码进行加盐哈希。"""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()
    return f"pbkdf2_sha256${salt}${digest}"


def verify_password(password: str, stored_hash: str) -> bool:
    """恒定时间密码校验。"""
    try:
        algo, salt, expected = stored_hash.split("$", 2)
    except ValueError:
        return False
    if algo != "pbkdf2_sha256":
        return False
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()
    return hmac.compare_digest(actual, expected)


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(encoded: str) -> bytes:
    padding = "=" * (-len(encoded) % 4)
    return base64.urlsafe_b64decode(encoded + padding)


def create_access_token(user_id: int, account: str, role_codes: list[str]) -> str:
    """签发自包含 HMAC-SHA256 访问令牌（无需额外第三方 JWT 库，零依赖冲突）。"""
    settings = get_settings()
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": str(user_id),
        "account": account,
        "roles": sorted(role_codes),
        "iat": now,
        "exp": now + settings.token_ttl_hours * 3600,
    }
    signing_input = (
        f"{_b64url_encode(json.dumps(header, separators=(',', ':')).encode('utf-8'))}."
        f"{_b64url_encode(json.dumps(payload, separators=(',', ':')).encode('utf-8'))}"
    )
    signature = hmac.new(
        settings.auth_secret_key.encode("utf-8"),
        signing_input.encode("ascii"),
        hashlib.sha256,
    ).digest()
    return f"{signing_input}.{_b64url_encode(signature)}"


def decode_access_token(token: str) -> dict:
    """验证令牌签名与过期时间。"""
    settings = get_settings()
    parts = token.split(".")
    if len(parts) != 3:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_TOKEN", "message": "无效的认证令牌格式"},
        )
    signing_input = f"{parts[0]}.{parts[1]}"
    expected_sig = hmac.new(
        settings.auth_secret_key.encode("utf-8"),
        signing_input.encode("ascii"),
        hashlib.sha256,
    ).digest()
    try:
        actual_sig = _b64url_decode(parts[2])
        payload = json.loads(_b64url_decode(parts[1]).decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_TOKEN", "message": "认证令牌解析失败"},
        ) from exc

    if not hmac.compare_digest(expected_sig, actual_sig):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_TOKEN", "message": "认证令牌签名无效"},
        )
    if int(payload.get("exp", 0)) < int(time.time()):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "TOKEN_EXPIRED", "message": "登录已过期，请重新登录"},
        )
    return payload


def get_current_auth(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> AuthContext:
    """提取并校验 Bearer Token，返回当前登录用户及角色集合。"""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "AUTH_REQUIRED", "message": "请先登录再访问该功能"},
        )
    token = authorization.removeprefix("Bearer ").strip()
    payload = decode_access_token(token)
    user_id = int(payload["sub"])
    stmt = (
        select(User)
        .options(joinedload(User.roles).joinedload(UserRole.role), joinedload(User.profile))
        .where(User.user_id == user_id, User.deleted_at.is_(None), User.status == "ACTIVE")
    )
    user = db.execute(stmt).unique().scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "USER_NOT_FOUND", "message": "用户不存在或已停用"},
        )
    role_codes = {ur.role.role_code for ur in user.roles if ur.role}
    return AuthContext(user=user, role_codes=role_codes)


def require_roles(*allowed_roles: str):
    """构造 RBAC 角色校验依赖。"""

    def _checker(auth: AuthContext = Depends(get_current_auth)) -> AuthContext:
        if not auth.has_any_role(*allowed_roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "FORBIDDEN_ROLE",
                    "message": f"当前账号无权执行该操作，需要角色：{', '.join(allowed_roles)}",
                },
            )
        return auth

    return _checker
