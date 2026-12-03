export interface UserProfile {
  education_level: string | null;
  grade: string | null;
  major: string | null;
  campus: string | null;
  consent_version: string;
  updated_at?: string | null;
}

export interface UserSummary {
  user_id: number;
  account: string;
  display_name: string;
  roles: string[];
  profile: UserProfile | null;
}

export interface DemoAccount {
  account: string;
  display_name: string;
  roles: string[];
  role_label: string;
  summary: string;
}

export interface Department {
  department_id: number;
  name: string;
  phone: string;
  office_location: string;
  official_url: string;
  service_hours: string;
  verified_at: string;
  status: string;
}

export interface PolicyAudience {
  audience_type: string;
  audience_value: string;
  match_operator: string;
}

export interface PolicyVersion {
  policy_version_id: number;
  policy_id: number;
  version_no: string;
  publish_date: string | null;
  expiry_status: string;
  last_verified_at: string | null;
  conditions_text: string;
  process_text: string;
  materials_text: string;
  location_text: string;
  deadline_text: string;
  has_dynamic_deadline: boolean;
  official_url: string;
  source_excerpt: string;
  keywords: string;
  status: string;
  created_by: number | null;
  verified_by: number | null;
  verified_at: string | null;
  verify_comment: string | null;
  created_at: string;
}

export interface PolicySummary {
  policy_id: number;
  matter_code: string;
  matter_name: string;
  title: string;
  summary: string;
  department_name: string;
  authority_level: number;
  status: string;
  is_favorited: boolean;
  matches_profile: boolean;
  audiences: PolicyAudience[];
  latest_version: PolicyVersion | null;
}

export interface PolicyDetail extends PolicySummary {
  department: Department;
  versions: PolicyVersion[];
}

export interface Citation {
  policy_id: number;
  policy_version_id: number;
  version_no: string;
  policy_name: string;
  publisher: string;
  official_url: string;
  last_verified_at: string | null;
  expiry_status: string;
  excerpt: string;
}

export interface ToolTrace {
  tool_name: string;
  request_summary: Record<string, unknown>;
  result_code: string;
  result_summary: string;
  policy_version_id: number | null;
  latency_ms: number;
}

export interface StructuredAnswer {
  badge: string;
  answer: string;
  conditions: string;
  intent: string;
  risk_level: string;
  gate_result: string;
  gate_reason: string;
  needs_clarification: boolean;
  clarification_options: string[];
  steps: string[];
  materials: string[];
  risk_notes: string[];
  citations: Citation[];
  suggested_actions: string[];
  tool_traces: ToolTrace[];
  model_provider: string;
  model_name: string;
  latency_ms: number;
  primary_policy_id: number | null;
}

export interface ChatMessage {
  message_id: number;
  conversation_id: number;
  role: 'USER' | 'ASSISTANT' | 'SYSTEM';
  content: string;
  intent_code?: string | null;
  risk_level?: string | null;
  model_provider?: string | null;
  model_name?: string | null;
  latency_ms?: number | null;
  created_at: string;
  structured?: StructuredAnswer | null;
}

export interface ConversationSummary {
  conversation_id: number;
  title: string;
  status: string;
  message_count: number;
  last_question: string;
  last_badge: string;
  created_at: string;
  updated_at: string;
}

export interface ConversationDetail {
  conversation_id: number;
  title: string;
  status: string;
  created_at: string;
  updated_at: string;
  messages: ChatMessage[];
}

export interface CompareAgentResponse {
  question: string;
  profile_snapshot: Record<string, string | null>;
  baseline: {
    answer: string;
    risks_exposed: string[];
    has_citations: boolean;
    used_profile_filter: boolean;
    used_evidence_gate: boolean;
    model_label: string;
  };
  domain_agent: StructuredAnswer;
  highlights: string[];
}

export interface ChecklistItem {
  item_id: number;
  item_order: number;
  content: string;
  required_flag: boolean;
  completed: boolean;
  note: string;
}

export interface Checklist {
  checklist_id: number;
  policy_id: number | null;
  title: string;
  source_note: string;
  status: string;
  created_at: string;
  items: ChecklistItem[];
}

export interface Reminder {
  reminder_id: number;
  policy_id: number | null;
  title: string;
  remind_at: string;
  channel: string;
  status: 'ACTIVE' | 'PAUSED' | 'DONE';
  idempotency_key: string;
  note: string;
  created_at: string;
}

export interface Favorite {
  favorite_id: number;
  target_type: string;
  target_id: number;
  policy_title: string;
  matter_name: string;
  created_at: string;
}

export interface Feedback {
  feedback_id: number;
  user_id: number;
  user_name: string;
  message_id: number | null;
  reason_code: string;
  description: string;
  status: string;
  handler_id: number | null;
  handled_note: string | null;
  created_at: string;
  updated_at: string;
}

export interface AdminStats {
  total_policies: number;
  published_policies: number;
  pending_verify_policies: number;
  draft_policies: number;
  pending_feedbacks: number;
  total_tool_calls: number;
  total_conversations: number;
}

export interface AuditLog {
  audit_id: number;
  actor_name: string;
  action: string;
  object_type: string;
  object_id: string;
  detail_json: string;
  created_at: string;
}

export interface HealthInfo {
  status: string;
  service: string;
  version: string;
  llm_mode: string;
  llm_model: string;
}
