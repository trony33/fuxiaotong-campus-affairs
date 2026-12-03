"""ORM 数据模型：严格对齐《奶娃工程_数据库设计说明书》。"""

from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    """平台用户最小身份表。"""

    __tablename__ = "user"

    user_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    account: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(80), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    profile: Mapped[UserProfile | None] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")
    roles: Mapped[list[UserRole]] = relationship(
        back_populates="user",
        foreign_keys="UserRole.user_id",
        cascade="all, delete-orphan",
    )


class UserProfile(Base):
    """个性化筛选画像表（一对一，最小化收集）。"""

    __tablename__ = "user_profile"

    user_id: Mapped[int] = mapped_column(ForeignKey("user.user_id", ondelete="CASCADE"), primary_key=True)
    education_level: Mapped[str | None] = mapped_column(String(20), nullable=True)
    grade: Mapped[str | None] = mapped_column(String(20), nullable=True)
    major: Mapped[str | None] = mapped_column(String(120), nullable=True)
    campus: Mapped[str | None] = mapped_column(String(80), nullable=True)
    consent_version: Mapped[str] = mapped_column(String(30), nullable=False, default="v1.0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user: Mapped[User] = relationship(back_populates="profile")


class Role(Base):
    """RBAC 角色定义表。"""

    __tablename__ = "role"

    role_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    role_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    role_name: Mapped[str] = mapped_column(String(80), nullable=False)


class UserRole(Base):
    """用户与角色关联表。"""

    __tablename__ = "user_role"

    user_id: Mapped[int] = mapped_column(ForeignKey("user.user_id", ondelete="CASCADE"), primary_key=True)
    role_id: Mapped[int] = mapped_column(ForeignKey("role.role_id", ondelete="CASCADE"), primary_key=True)
    granted_by: Mapped[int | None] = mapped_column(ForeignKey("user.user_id"), nullable=True)
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    user: Mapped[User] = relationship(back_populates="roles", foreign_keys=[user_id])
    role: Mapped[Role] = relationship()


class Department(Base):
    """负责部门及已核验官方联系方式表。"""

    __tablename__ = "department"

    department_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    phone: Mapped[str] = mapped_column(String(64), nullable=False)
    office_location: Mapped[str] = mapped_column(String(200), nullable=False)
    official_url: Mapped[str] = mapped_column(String(500), nullable=False)
    service_hours: Mapped[str] = mapped_column(String(120), nullable=False, default="工作日 08:20-11:40, 14:00-17:20")
    verified_at: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="VERIFIED")


class Policy(Base):
    """政策主表（稳定业务对象，不随版本覆盖）。"""

    __tablename__ = "policy"
    __table_args__ = (Index("idx_policy_matter_status", "matter_code", "status"),)

    policy_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    matter_code: Mapped[str] = mapped_column(String(40), nullable=False)  # LEAVE / SCHOLARSHIP / ACADEMIC
    matter_name: Mapped[str] = mapped_column(String(60), nullable=False)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    publisher_department_id: Mapped[int] = mapped_column(ForeignKey("department.department_id"), nullable=False)
    authority_level: Mapped[int] = mapped_column(Integer, nullable=False, default=1)  # 1=校级, 2=部门级, 3=学院级
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="DRAFT")  # DRAFT/PENDING_VERIFY/PUBLISHED/OFFLINE
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    department: Mapped[Department] = relationship()
    versions: Mapped[list[PolicyVersion]] = relationship(
        back_populates="policy",
        cascade="all, delete-orphan",
        order_by="desc(PolicyVersion.policy_version_id)",
    )
    audiences: Mapped[list[PolicyAudience]] = relationship(back_populates="policy", cascade="all, delete-orphan")


class PolicyVersion(Base):
    """政策版本表（保留历史版本以支持回答引用追溯）。"""

    __tablename__ = "policy_version"
    __table_args__ = (
        UniqueConstraint("policy_id", "version_no", name="uq_policy_version_no"),
        Index("idx_pv_policy_status_expiry", "policy_id", "status", "expiry_status"),
    )

    policy_version_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    policy_id: Mapped[int] = mapped_column(ForeignKey("policy.policy_id", ondelete="CASCADE"), nullable=False)
    version_no: Mapped[str] = mapped_column(String(40), nullable=False)
    publish_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expiry_status: Mapped[str] = mapped_column(String(20), nullable=False, default="VALID")  # VALID/MAY_EXPIRE/EXPIRED
    last_verified_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    conditions_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    process_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    materials_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    location_text: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    deadline_text: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    has_dynamic_deadline: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    official_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    source_excerpt: Mapped[str] = mapped_column(Text, nullable=False)
    keywords: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="DRAFT")  # DRAFT/PENDING_VERIFY/PUBLISHED/REJECTED/ARCHIVED
    created_by: Mapped[int | None] = mapped_column(ForeignKey("user.user_id"), nullable=True)
    verified_by: Mapped[int | None] = mapped_column(ForeignKey("user.user_id"), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verify_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    policy: Mapped[Policy] = relationship(back_populates="versions")


class PolicyAudience(Base):
    """政策适用对象维度表。"""

    __tablename__ = "policy_audience"
    __table_args__ = (Index("idx_audience_type_val", "audience_type", "audience_value", "policy_id"),)

    policy_audience_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    policy_id: Mapped[int] = mapped_column(ForeignKey("policy.policy_id", ondelete="CASCADE"), nullable=False)
    audience_type: Mapped[str] = mapped_column(String(40), nullable=False)  # EDUCATION_LEVEL / GRADE / CAMPUS / MAJOR
    audience_value: Mapped[str] = mapped_column(String(120), nullable=False)
    match_operator: Mapped[str] = mapped_column(String(20), nullable=False, default="EQ")

    policy: Mapped[Policy] = relationship(back_populates="audiences")


class Conversation(Base):
    """用户会话表（按用户严格隔离）。"""

    __tablename__ = "conversation"
    __table_args__ = (Index("idx_conv_user_updated", "user_id", "updated_at"),)

    conversation_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.user_id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False, default="新办事咨询")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    messages: Mapped[list[Message]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="Message.message_id",
    )


class Message(Base):
    """会话消息表。"""

    __tablename__ = "message"
    __table_args__ = (Index("idx_msg_conv_created", "conversation_id", "created_at"),)

    message_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversation.conversation_id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.user_id", ondelete="CASCADE"), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # USER / ASSISTANT / SYSTEM
    content: Mapped[str] = mapped_column(Text, nullable=False)
    intent_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    risk_level: Mapped[str | None] = mapped_column(String(20), nullable=True)  # LOW / MEDIUM / HIGH / UNKNOWN
    model_provider: Mapped[str | None] = mapped_column(String(60), nullable=True)
    model_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    conversation: Mapped[Conversation] = relationship(back_populates="messages")
    answer: Mapped[Answer | None] = relationship(back_populates="message", uselist=False, cascade="all, delete-orphan")
    citations: Mapped[list[Citation]] = relationship(
        back_populates="message",
        cascade="all, delete-orphan",
        order_by="Citation.citation_order",
    )


class Answer(Base):
    """结构化回答快照表。"""

    __tablename__ = "answer"

    answer_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("message.message_id", ondelete="CASCADE"), unique=True, nullable=False)
    badge: Mapped[str] = mapped_column(String(60), nullable=False, default="已核验政策")
    answer_text: Mapped[str] = mapped_column(Text, nullable=False)
    conditions_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    steps_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    materials_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    risk_notes_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    suggested_actions_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    clarification_options_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    needs_clarification: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    gate_result: Mapped[str] = mapped_column(String(30), nullable=False, default="PASS")  # PASS / WARN / DEGRADED / CLARIFY / BLOCKED
    gate_reason: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    message: Mapped[Message] = relationship(back_populates="answer")


class Citation(Base):
    """回答引用表（绑定到不可变政策版本，保证可追溯性）。"""

    __tablename__ = "citation"
    __table_args__ = (Index("idx_citation_msg_order", "message_id", "citation_order"),)

    citation_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("message.message_id", ondelete="CASCADE"), nullable=False)
    policy_version_id: Mapped[int] = mapped_column(ForeignKey("policy_version.policy_version_id"), nullable=False)
    field_name: Mapped[str] = mapped_column(String(60), nullable=False, default="source_excerpt")
    excerpt: Mapped[str] = mapped_column(Text, nullable=False)
    citation_order: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    message: Mapped[Message] = relationship(back_populates="citations")
    policy_version: Mapped[PolicyVersion] = relationship()


class Checklist(Base):
    """用户确认后生成的材料准备清单。"""

    __tablename__ = "checklist"

    checklist_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.user_id", ondelete="CASCADE"), nullable=False, index=True)
    policy_id: Mapped[int | None] = mapped_column(ForeignKey("policy.policy_id"), nullable=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    source_note: Mapped[str] = mapped_column(String(200), nullable=False, default="用户确认后生成")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    items: Mapped[list[ChecklistItem]] = relationship(
        back_populates="checklist",
        cascade="all, delete-orphan",
        order_by="ChecklistItem.item_order",
    )


class ChecklistItem(Base):
    """材料清单明细项。"""

    __tablename__ = "checklist_item"

    item_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    checklist_id: Mapped[int] = mapped_column(ForeignKey("checklist.checklist_id", ondelete="CASCADE"), nullable=False)
    item_order: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    content: Mapped[str] = mapped_column(String(300), nullable=False)
    required_flag: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    completed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    note: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    checklist: Mapped[Checklist] = relationship(back_populates="items")


class Reminder(Base):
    """个人站内提醒（不代表学校官方通知，含幂等键防重）。"""

    __tablename__ = "reminder"
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_reminder_user_idempotency"),
        Index("idx_reminder_user_status_at", "user_id", "status", "remind_at"),
    )

    reminder_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.user_id", ondelete="CASCADE"), nullable=False)
    policy_id: Mapped[int | None] = mapped_column(ForeignKey("policy.policy_id"), nullable=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    remind_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    channel: Mapped[str] = mapped_column(String(30), nullable=False, default="IN_APP")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")  # ACTIVE / PAUSED / DONE
    idempotency_key: Mapped[str] = mapped_column(String(120), nullable=False)
    note: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class Favorite(Base):
    """政策收藏表。"""

    __tablename__ = "favorite"
    __table_args__ = (UniqueConstraint("user_id", "target_type", "target_id", name="uq_favorite_user_target"),)

    favorite_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.user_id", ondelete="CASCADE"), nullable=False, index=True)
    target_type: Mapped[str] = mapped_column(String(30), nullable=False, default="POLICY")
    target_id: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Feedback(Base):
    """用户问题与错误反馈表。"""

    __tablename__ = "feedback"
    __table_args__ = (Index("idx_feedback_status_created", "status", "created_at"),)

    feedback_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.user_id", ondelete="CASCADE"), nullable=False)
    message_id: Mapped[int | None] = mapped_column(ForeignKey("message.message_id"), nullable=True)
    reason_code: Mapped[str] = mapped_column(String(40), nullable=False)  # WRONG/OUTDATED/MISSING_SOURCE/NOT_SOLVED/OTHER
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="PENDING")  # PENDING/IN_PROGRESS/RESOLVED
    handler_id: Mapped[int | None] = mapped_column(ForeignKey("user.user_id"), nullable=True)
    handled_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class ToolCallLog(Base):
    """Agent 受控工具调用审计日志表。"""

    __tablename__ = "tool_call_log"
    __table_args__ = (Index("idx_tool_log_conv_created", "conversation_id", "created_at"),)

    tool_call_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("user.user_id"), nullable=True)
    conversation_id: Mapped[int | None] = mapped_column(ForeignKey("conversation.conversation_id", ondelete="SET NULL"), nullable=True)
    message_id: Mapped[int | None] = mapped_column(ForeignKey("message.message_id", ondelete="SET NULL"), nullable=True)
    tool_name: Mapped[str] = mapped_column(String(80), nullable=False)
    request_json: Mapped[str] = mapped_column(Text, nullable=False)
    result_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    result_code: Mapped[str] = mapped_column(String(40), nullable=False, default="OK")
    policy_version_id: Mapped[int | None] = mapped_column(ForeignKey("policy_version.policy_version_id"), nullable=True)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AuditLog(Base):
    """管理端关键操作审计日志表。"""

    __tablename__ = "audit_log"

    audit_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("user.user_id"), nullable=True)
    action: Mapped[str] = mapped_column(String(60), nullable=False)
    object_type: Mapped[str] = mapped_column(String(40), nullable=False)
    object_id: Mapped[str] = mapped_column(String(60), nullable=False)
    detail_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
