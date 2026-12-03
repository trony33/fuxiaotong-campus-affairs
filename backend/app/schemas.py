"""Pydantic 请求与响应模型定义。"""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field


class UserProfileDTO(BaseModel):
    education_level: str | None = None
    grade: str | None = None
    major: str | None = None
    campus: str | None = None
    consent_version: str = "v1.0"
    updated_at: datetime | None = None


class UserProfilePatch(BaseModel):
    education_level: str | None = Field(default=None, max_length=20)
    grade: str | None = Field(default=None, max_length=20)
    major: str | None = Field(default=None, max_length=120)
    campus: str | None = Field(default=None, max_length=80)


class UserSummaryDTO(BaseModel):
    user_id: int
    account: str
    display_name: str
    roles: list[str]
    profile: UserProfileDTO | None = None


class LoginRequest(BaseModel):
    account: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=128)


class RegisterRequest(BaseModel):
    account: str = Field(min_length=3, max_length=64, pattern="^[A-Za-z0-9_.-]+$")
    display_name: str = Field(min_length=1, max_length=40)
    password: str = Field(min_length=6, max_length=128)
    education_level: str | None = Field(default="本科", max_length=20)
    grade: str | None = Field(default=None, max_length=20)
    major: str | None = Field(default=None, max_length=120)
    campus: str | None = Field(default="旗山校区", max_length=80)


class DemoSwitchRequest(BaseModel):
    account: str = Field(min_length=1, max_length=128)


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "Bearer"
    user: UserSummaryDTO


class DemoAccountDTO(BaseModel):
    account: str
    display_name: str
    roles: list[str]
    role_label: str
    summary: str


class DepartmentDTO(BaseModel):
    department_id: int
    name: str
    phone: str
    office_location: str
    official_url: str
    service_hours: str
    verified_at: date
    status: str


class PolicyAudienceDTO(BaseModel):
    audience_type: str
    audience_value: str
    match_operator: str = "EQ"


class PolicyVersionDTO(BaseModel):
    policy_version_id: int
    policy_id: int
    version_no: str
    publish_date: date | None
    expiry_status: str
    last_verified_at: date | None
    conditions_text: str
    process_text: str
    materials_text: str
    location_text: str
    deadline_text: str
    has_dynamic_deadline: bool
    official_url: str
    source_excerpt: str
    keywords: str
    status: str
    created_by: int | None
    verified_by: int | None
    verified_at: datetime | None
    verify_comment: str | None
    created_at: datetime


class PolicySummaryDTO(BaseModel):
    policy_id: int
    matter_code: str
    matter_name: str
    title: str
    summary: str
    department_name: str
    authority_level: int
    status: str
    is_favorited: bool = False
    matches_profile: bool = True
    audiences: list[PolicyAudienceDTO] = Field(default_factory=list)
    latest_version: PolicyVersionDTO | None = None


class PolicyDetailDTO(PolicySummaryDTO):
    department: DepartmentDTO
    versions: list[PolicyVersionDTO] = Field(default_factory=list)


class CitationDTO(BaseModel):
    policy_id: int
    policy_version_id: int
    version_no: str
    policy_name: str
    publisher: str
    official_url: str
    last_verified_at: date | None
    expiry_status: str
    excerpt: str


class ToolTraceDTO(BaseModel):
    tool_name: str
    request_summary: dict
    result_code: str
    result_summary: str
    policy_version_id: int | None = None
    latency_ms: int = 0


class StructuredAnswerDTO(BaseModel):
    badge: str
    answer: str
    conditions: str = ""
    intent: str
    risk_level: str
    gate_result: str
    gate_reason: str
    needs_clarification: bool = False
    clarification_options: list[str] = Field(default_factory=list)
    steps: list[str] = Field(default_factory=list)
    materials: list[str] = Field(default_factory=list)
    risk_notes: list[str] = Field(default_factory=list)
    citations: list[CitationDTO] = Field(default_factory=list)
    suggested_actions: list[str] = Field(default_factory=list)
    tool_traces: list[ToolTraceDTO] = Field(default_factory=list)
    model_provider: str = "deterministic-domain-engine"
    model_name: str = "fuxiaotong-rule-rag-v1"
    latency_ms: int = 0
    primary_policy_id: int | None = None


class ConversationCreateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=160)


class ConversationMessageRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)


class MessageDTO(BaseModel):
    message_id: int
    conversation_id: int
    role: str
    content: str
    intent_code: str | None = None
    risk_level: str | None = None
    model_provider: str | None = None
    model_name: str | None = None
    latency_ms: int | None = None
    created_at: datetime
    structured: StructuredAnswerDTO | None = None


class ConversationSummaryDTO(BaseModel):
    conversation_id: int
    title: str
    status: str
    message_count: int = 0
    last_question: str = ""
    last_badge: str = ""
    created_at: datetime
    updated_at: datetime


class ConversationDetailDTO(BaseModel):
    conversation_id: int
    title: str
    status: str
    created_at: datetime
    updated_at: datetime
    messages: list[MessageDTO] = Field(default_factory=list)


class SendMessageResponse(BaseModel):
    conversation_id: int
    user_message: MessageDTO
    assistant_message: MessageDTO


class CompareAgentRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)


class BaselineComparisonDTO(BaseModel):
    answer: str
    risks_exposed: list[str]
    has_citations: bool = False
    used_profile_filter: bool = False
    used_evidence_gate: bool = False
    model_label: str


class CompareAgentResponse(BaseModel):
    question: str
    profile_snapshot: dict
    baseline: BaselineComparisonDTO
    domain_agent: StructuredAnswerDTO
    highlights: list[str]


class ChecklistCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    policy_id: int | None = None
    source_note: str = Field(default="用户确认后生成", max_length=200)
    items: list[str] = Field(default_factory=list)


class ChecklistItemPatch(BaseModel):
    completed: bool | None = None
    note: str | None = Field(default=None, max_length=300)


class ChecklistItemDTO(BaseModel):
    item_id: int
    item_order: int
    content: str
    required_flag: bool
    completed: bool
    note: str


class ChecklistDTO(BaseModel):
    checklist_id: int
    policy_id: int | None
    title: str
    source_note: str
    status: str
    created_at: datetime
    items: list[ChecklistItemDTO] = Field(default_factory=list)


class ReminderCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    remind_at: datetime
    policy_id: int | None = None
    channel: str = Field(default="IN_APP", max_length=30)
    idempotency_key: str | None = Field(default=None, max_length=120)
    note: str = Field(default="", max_length=300)


class ReminderPatchRequest(BaseModel):
    status: str | None = Field(default=None, pattern="^(ACTIVE|PAUSED|DONE)$")
    title: str | None = Field(default=None, min_length=1, max_length=160)
    remind_at: datetime | None = None


class ReminderDTO(BaseModel):
    reminder_id: int
    policy_id: int | None
    title: str
    remind_at: datetime
    channel: str
    status: str
    idempotency_key: str
    note: str
    created_at: datetime


class FavoriteCreateRequest(BaseModel):
    target_type: str = Field(default="POLICY", max_length=30)
    target_id: int


class FavoriteDTO(BaseModel):
    favorite_id: int
    target_type: str
    target_id: int
    policy_title: str = ""
    matter_name: str = ""
    created_at: datetime


class FeedbackCreateRequest(BaseModel):
    message_id: int | None = None
    reason_code: str = Field(pattern="^(WRONG|OUTDATED|MISSING_SOURCE|NOT_SOLVED|OTHER)$")
    description: str = Field(min_length=2, max_length=1000)


class FeedbackHandleRequest(BaseModel):
    status: str = Field(pattern="^(IN_PROGRESS|RESOLVED)$")
    handled_note: str = Field(min_length=2, max_length=1000)


class FeedbackDTO(BaseModel):
    feedback_id: int
    user_id: int
    user_name: str = ""
    message_id: int | None
    reason_code: str
    description: str
    status: str
    handler_id: int | None
    handled_note: str | None
    created_at: datetime
    updated_at: datetime


class AdminPolicyDraftCreate(BaseModel):
    policy_id: int | None = None  # 若提供，则为已有政策创建新版本草稿，不覆盖历史版本
    matter_code: str = Field(pattern="^(LEAVE|SCHOLARSHIP|ACADEMIC|CAREER|CAMPUS_LIFE|OTHER)$")
    matter_name: str = Field(min_length=1, max_length=60)
    title: str = Field(min_length=2, max_length=240)
    summary: str = Field(min_length=2, max_length=600)
    publisher_department_id: int
    version_no: str = Field(min_length=1, max_length=40)
    publish_date: date | None = None
    expiry_status: str = Field(default="VALID", pattern="^(VALID|MAY_EXPIRE|EXPIRED)$")
    conditions_text: str = Field(min_length=2)
    process_text: str = Field(min_length=2)
    materials_text: str = Field(min_length=1)
    location_text: str = ""
    deadline_text: str = ""
    has_dynamic_deadline: bool = False
    official_url: str = Field(min_length=8, max_length=1000)
    source_excerpt: str = Field(min_length=4)
    keywords: str = ""
    education_levels: list[str] = Field(default_factory=lambda: ["本科"])


class AdminVerifyRequest(BaseModel):
    policy_version_id: int
    approved: bool
    comment: str = Field(min_length=2, max_length=500)


class AdminPublishRequest(BaseModel):
    policy_version_id: int


class AdminStatsDTO(BaseModel):
    total_policies: int
    published_policies: int
    pending_verify_policies: int
    draft_policies: int
    pending_feedbacks: int
    total_tool_calls: int
    total_conversations: int


class AuditLogDTO(BaseModel):
    audit_id: int
    actor_name: str
    action: str
    object_type: str
    object_id: str
    detail_json: str
    created_at: datetime
