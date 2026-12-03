import type {
  AdminStats,
  AuditLog,
  Checklist,
  CompareAgentResponse,
  ConversationDetail,
  ConversationSummary,
  DemoAccount,
  Department,
  Favorite,
  Feedback,
  HealthInfo,
  PolicyDetail,
  PolicySummary,
  Reminder,
  ToolTrace,
  UserProfile,
  UserSummary,
} from './types';

const API_BASE = '/api/v1';
const TOKEN_KEY = 'fuxiaotong_access_token';

export function getSavedToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setSavedToken(token: string | null): void {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  code: string;
  status: number;
  constructor(message: string, code = 'API_ERROR', status = 500) {
    super(message);
    this.code = code;
    this.status = status;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getSavedToken();
  const headers = new Headers(init.headers);
  if (token) headers.set('Authorization', `Bearer ${token}`);
  if (init.body && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  const resp = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (resp.status === 204) return undefined as T;
  const contentType = resp.headers.get('content-type') || '';
  if (!resp.ok) {
    let message = `请求失败 (${resp.status})`;
    let code = 'HTTP_ERROR';
    if (contentType.includes('application/json')) {
      const errBody = await resp.json().catch(() => null);
      if (errBody?.message) message = errBody.message;
      if (errBody?.code) code = errBody.code;
    }
    throw new ApiError(message, code, resp.status);
  }
  if (contentType.includes('application/json')) {
    return (await resp.json()) as T;
  }
  return (await resp.text()) as T;
}

export const api = {
  health: () => request<HealthInfo>('/health'),

  listDemoAccounts: () => request<DemoAccount[]>('/auth/demo-accounts'),
  demoSwitch: (account: string) =>
    request<{ access_token: string; user: UserSummary }>('/auth/demo-switch', {
      method: 'POST',
      body: JSON.stringify({ account }),
    }),
  login: (account: string, password: string) =>
    request<{ access_token: string; user: UserSummary }>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ account, password }),
    }),
  register: (payload: {
    account: string;
    display_name: string;
    password: string;
    education_level?: string;
    grade?: string;
    major?: string;
    campus?: string;
  }) =>
    request<{ access_token: string; user: UserSummary }>('/auth/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  me: () => request<UserSummary>('/auth/me'),

  getProfile: () => request<UserProfile>('/me/profile'),
  updateProfile: (patch: Partial<UserProfile>) =>
    request<UserProfile>('/me/profile', {
      method: 'PATCH',
      body: JSON.stringify(patch),
    }),
  clearProfile: () =>
    request<UserProfile>('/me/profile', {
      method: 'DELETE',
    }),

  listPolicies: (params?: { matter?: string; q?: string; onlyProfileMatch?: boolean }) => {
    const usp = new URLSearchParams();
    if (params?.matter && params.matter !== 'all') usp.set('matter', params.matter);
    if (params?.q) usp.set('q', params.q);
    if (params?.onlyProfileMatch) usp.set('only_profile_match', 'true');
    const qs = usp.toString();
    return request<PolicySummary[]>(`/policies${qs ? `?${qs}` : ''}`);
  },
  getPolicyDetail: (id: number) => request<PolicyDetail>(`/policies/${id}`),
  listDepartments: () => request<Department[]>('/departments'),

  listConversations: () => request<ConversationSummary[]>('/conversations'),
  createConversation: (title?: string) =>
    request<ConversationSummary>('/conversations', {
      method: 'POST',
      body: JSON.stringify({ title }),
    }),
  getConversation: (id: number) => request<ConversationDetail>(`/conversations/${id}`),
  deleteConversation: (id: number) =>
    request<void>(`/conversations/${id}`, { method: 'DELETE' }),
  sendMessage: (conversationId: number, question: string) =>
    request<{ conversation_id: number; user_message: any; assistant_message: any }>(
      `/conversations/${conversationId}/messages`,
      {
        method: 'POST',
        body: JSON.stringify({ question }),
      }
    ),
  compareAgent: (question: string) =>
    request<CompareAgentResponse>('/agent/compare', {
      method: 'POST',
      body: JSON.stringify({ question }),
    }),

  listChecklists: () => request<Checklist[]>('/checklists'),
  createChecklist: (payload: {
    title: string;
    policy_id?: number | null;
    source_note?: string;
    items: string[];
  }) =>
    request<Checklist>('/checklists', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  toggleChecklistItem: (checklistId: number, itemId: number, completed: boolean) =>
    request<Checklist>(`/checklists/${checklistId}/items/${itemId}`, {
      method: 'PATCH',
      body: JSON.stringify({ completed }),
    }),
  deleteChecklist: (checklistId: number) =>
    request<void>(`/checklists/${checklistId}`, { method: 'DELETE' }),
  exportChecklistMarkdown: (checklistId: number) =>
    request<string>(`/checklists/${checklistId}/export`),

  listReminders: () => request<Reminder[]>('/reminders'),
  createReminder: (payload: {
    title: string;
    remind_at: string;
    policy_id?: number | null;
    note?: string;
    idempotency_key?: string;
  }) =>
    request<Reminder>('/reminders', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateReminder: (id: number, payload: { status?: 'ACTIVE' | 'PAUSED' | 'DONE' }) =>
    request<Reminder>(`/reminders/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteReminder: (id: number) =>
    request<void>(`/reminders/${id}`, { method: 'DELETE' }),

  listFavorites: () => request<Favorite[]>('/favorites'),
  addFavorite: (policyId: number) =>
    request<Favorite>('/favorites', {
      method: 'POST',
      body: JSON.stringify({ target_type: 'POLICY', target_id: policyId }),
    }),
  removeFavorite: (policyId: number) =>
    request<void>(`/favorites/${policyId}`, { method: 'DELETE' }),

  listMyFeedback: () => request<Feedback[]>('/feedback'),
  submitFeedback: (payload: {
    reason_code: string;
    description: string;
    message_id?: number | null;
  }) =>
    request<Feedback>('/feedback', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // 管理端
  adminStats: () => request<AdminStats>('/admin/stats'),
  adminPolicies: () => request<PolicyDetail[]>('/admin/policies'),
  adminCreateDraft: (payload: Record<string, unknown>) =>
    request<PolicyDetail>('/admin/policies/drafts', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  adminVerify: (policyId: number, policyVersionId: number, approved: boolean, comment: string) =>
    request<PolicyDetail>(`/admin/policies/${policyId}/verify`, {
      method: 'POST',
      body: JSON.stringify({ policy_version_id: policyVersionId, approved, comment }),
    }),
  adminPublish: (policyId: number, policyVersionId: number) =>
    request<PolicyDetail>(`/admin/policies/${policyId}/publish`, {
      method: 'POST',
      body: JSON.stringify({ policy_version_id: policyVersionId }),
    }),
  adminOffline: (policyId: number) =>
    request<PolicyDetail>(`/admin/policies/${policyId}/offline`, {
      method: 'POST',
    }),
  adminFeedbacks: () => request<Feedback[]>('/admin/feedbacks'),
  adminHandleFeedback: (feedbackId: number, status: 'IN_PROGRESS' | 'RESOLVED', handledNote: string) =>
    request<Feedback>(`/admin/feedbacks/${feedbackId}`, {
      method: 'PATCH',
      body: JSON.stringify({ status, handled_note: handledNote }),
    }),
  adminAuditLogs: () => request<AuditLog[]>('/admin/audit-logs'),
  adminToolLogs: () => request<ToolTrace[]>('/admin/tool-logs'),
};
