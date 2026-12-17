import type { AssistantAnswer, Triage, FirmReport, Dashboard, Deadline, Holiday, InboxItem, KnowledgeHit, KnowledgeStatus, Matter, Message, Party, Review, Task, User } from './types';

const TOKEN_KEY = 'lawlab-token';

export const getToken = () => localStorage.getItem(TOKEN_KEY);
export const setToken = (t: string | null) =>
  t ? localStorage.setItem(TOKEN_KEY, t) : localStorage.removeItem(TOKEN_KEY);

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken();
  const res = await fetch(path, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...options.headers,
    },
  });
  if (!res.ok) {
    let detail = `Error ${res.status}`;
    try {
      const body = await res.json();
      detail = body.detail ?? detail;
    } catch { /* respuesta sin JSON */ }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  login: (email: string, password: string) =>
    request<{ token: string; user: User }>('/api/v2/auth/login', {
      method: 'POST', body: JSON.stringify({ email, password }),
    }),
  logout: () => request('/api/v2/auth/logout', { method: 'POST' }),
  me: () => request<{ user: User }>('/api/v2/auth/me'),
  dashboard: () => request<Dashboard>('/api/v2/dashboard'),
  matters: () => request<Matter[]>('/api/v2/matters'),
  matter: (id: string) => request<Matter>(`/api/v2/matters/${id}`),
  createMatter: (data: Record<string, unknown>) =>
    request<Matter>('/api/v2/matters', { method: 'POST', body: JSON.stringify(data) }),
  patchMatter: (id: string, data: Record<string, unknown>) =>
    request<Matter>(`/api/v2/matters/${id}`, { method: 'PATCH', body: JSON.stringify(data) }),
  addActivity: (id: string, data: Record<string, unknown>) =>
    request(`/api/v2/matters/${id}/activities`, { method: 'POST', body: JSON.stringify(data) }),
  addDocument: (id: string, data: Record<string, unknown>) =>
    request(`/api/v2/matters/${id}/documents`, { method: 'POST', body: JSON.stringify(data) }),
  addVersion: (docId: string, data: Record<string, unknown>) =>
    request(`/api/v2/documents/${docId}/versions`, { method: 'POST', body: JSON.stringify(data) }),
  severance: (id: string, data: Record<string, unknown>) =>
    request(`/api/v2/matters/${id}/calculations/despido`, {
      method: 'POST', body: JSON.stringify(data),
    }),
  deadlines: () => request<Deadline[]>('/api/v2/deadlines'),
  dismissalDeadline: (id: string, data: Record<string, unknown>) =>
    request<Deadline>(`/api/v2/matters/${id}/deadlines/despido`, {
      method: 'POST', body: JSON.stringify(data),
    }),
  tasks: (mine = false) => request<Task[]>(`/api/v2/tasks${mine ? '?mine=true' : ''}`),
  createTask: (id: string, data: Record<string, unknown>) =>
    request<Task>(`/api/v2/matters/${id}/tasks`, {
      method: 'POST', body: JSON.stringify(data),
    }),
  patchTask: (taskId: string, data: Record<string, unknown>) =>
    request<Task>(`/api/v2/tasks/${taskId}`, {
      method: 'PATCH', body: JSON.stringify(data),
    }),
  checklistDespido: (id: string) =>
    request<{ created: number }>(`/api/v2/matters/${id}/tasks/checklist-despido`, {
      method: 'POST', body: JSON.stringify({}),
    }),
  reviews: () => request<Review[]>('/api/v2/reviews'),
  requestReview: (id: string, note: string) =>
    request<Review>(`/api/v2/matters/${id}/reviews`, {
      method: 'POST', body: JSON.stringify({ note }),
    }),
  decideReview: (reviewId: string, decision: string, note: string) =>
    request<Review>(`/api/v2/reviews/${reviewId}/decision`, {
      method: 'POST', body: JSON.stringify({ decision, note }),
    }),
  holidays: () => request<{ note: string; holidays: Holiday[] }>('/api/v2/holidays'),
  users: () => request<{ id: string; name: string; role: string }[]>('/api/v2/users'),
  parties: () => request<Party[]>('/api/v2/parties'),
  createParty: (data: Record<string, unknown>) =>
    request<Party>('/api/v2/parties', { method: 'POST', body: JSON.stringify(data) }),
  knowledgeStatus: () => request<KnowledgeStatus>('/api/v2/knowledge/status'),
  knowledgeSearch: (q: string) =>
    request<{ query: string; legislation: KnowledgeHit[]; internal: KnowledgeHit[] }>(
      `/api/v2/knowledge/search?q=${encodeURIComponent(q)}`),
  assistantAsk: (data: Record<string, unknown>) =>
    request<AssistantAnswer>('/api/v2/assistant/ask', {
      method: 'POST', body: JSON.stringify(data),
    }),
  communications: () => request<InboxItem[]>('/api/v2/communications'),
  messages: (id: string) => request<Message[]>(`/api/v2/matters/${id}/messages`),
  sendMessage: (id: string, body: string) =>
    request<Message>(`/api/v2/matters/${id}/messages`,
      { method: 'POST', body: JSON.stringify({ body }) }),
  templateMessage: (id: string, template: string, document = '') =>
    request(`/api/v2/matters/${id}/messages/template`,
      { method: 'POST', body: JSON.stringify({ template, document }) }),
  uploadDocument: async (id: string, file: File, requestId = '', visibility = 'cliente', title = '') => {
    const form = new FormData();
    form.append('file', file); form.append('title', title.trim() || file.name);
    form.append('visibility', visibility);
    if (requestId) form.append('request_id', requestId);
    const token = getToken();
    const res = await fetch(`/api/v2/matters/${id}/documents/upload`, {
      method: 'POST', body: form,
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail ?? `Error ${res.status}`);
    return res.json();
  },
  uploadDocumentVersion: async (docId: string, file: File) => {
    const form = new FormData();
    form.append('file', file);
    const token = getToken();
    const res = await fetch(`/api/v2/documents/${docId}/versions/upload`, {
      method: 'POST', body: form,
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail ?? `Error ${res.status}`);
    return res.json();
  },
  downloadDocumentVersion: async (docId: string, version: number, filename = 'documento') => {
    const token = getToken();
    const res = await fetch(`/api/v2/documents/${docId}/versions/${version}/download`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail ?? `Error ${res.status}`);
    const url = URL.createObjectURL(await res.blob());
    const a = document.createElement('a');
    a.href = url; a.download = filename || `documento-v${version}`; a.click();
    URL.revokeObjectURL(url);
  },
  triages: () => request<Triage[]>('/api/v2/triage'),
  createTriage: (data: Record<string, unknown>) =>
    request<Triage>('/api/v2/triage', { method: 'POST', body: JSON.stringify(data) }),
  decideTriage: (id: string, data: Record<string, unknown>) =>
    request<Triage>(`/api/v2/triage/${id}/decision`,
      { method: 'POST', body: JSON.stringify(data) }),
  inbox: () => request<any[]>('/api/v2/inbox'),
  inboxDigest: () => request<any>('/api/v2/inbox/digest'),
  inboxSimulate: () => request<any>('/api/v2/inbox/simulate', { method: 'POST' }),
  inboxImport: (data: Record<string, unknown>) =>
    request<any>('/api/v2/inbox/import', { method: 'POST', body: JSON.stringify(data) }),
  inboxPaste: (data: Record<string, unknown>) =>
    request<any>('/api/v2/inbox/paste', { method: 'POST', body: JSON.stringify(data) }),
  inboxEmailImport: (raw: string, consent_confirmed=false) =>
    request<any>('/api/v2/inbox/email/import', { method: 'POST', body: JSON.stringify({ raw, consent_confirmed }) }),
  inboxRestore: (id: string) =>
    request<any>(`/api/v2/inbox/${id}/restore`, { method: 'POST' }),
  inboxDecision: (id: string, data: Record<string, unknown>) =>
    request<any>(`/api/v2/inbox/${id}/decision`,
      { method: 'POST', body: JSON.stringify(data) }),
  drafts: () => request<any[]>('/api/v2/drafts'),
  matterDrafts: (id: string) => request<any[]>(`/api/v2/matters/${id}/drafts`),
  generateDrafts: (id: string) =>
    request<any[]>(`/api/v2/matters/${id}/drafts/generate`, { method: 'POST' }),
  decideDraft: (id: string, data: Record<string, unknown>) =>
    request<any>(`/api/v2/drafts/${id}/decision`,
      { method: 'POST', body: JSON.stringify(data) }),
  exportDraft: async (id: string, format: 'md' | 'docx' | 'pdf') => {
    const token = getToken();
    const res = await fetch(`/api/v2/drafts/${id}/export?format=${format}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) throw new Error(`Error ${res.status}`);
    const url = URL.createObjectURL(await res.blob());
    const a = document.createElement('a');
    a.href = url; a.download = `escrito.${format}`; a.click();
    URL.revokeObjectURL(url);
  },
  reports: () => request<FirmReport>('/api/v2/reports'),
  exportReport: async (format: 'csv' | 'json') => {
    const token = getToken();
    const res = await fetch(`/api/v2/reports/export?format=${format}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) throw new Error(`Error ${res.status}`);
    const url = URL.createObjectURL(await res.blob());
    const a = document.createElement('a');
    a.href = url; a.download = `lawlab-informe.${format}`; a.click();
    URL.revokeObjectURL(url);
  },
  fees: (id: string) => request<unknown[]>(`/api/v2/matters/${id}/fees`),
  createFee: (id: string, data: Record<string, unknown>) =>
    request(`/api/v2/matters/${id}/fees`,
      { method: 'POST', body: JSON.stringify(data) }),
  whatsappConversations: () => request<any[]>('/api/v2/whatsapp/conversations'),
  whatsappSimulate: (data: Record<string, unknown>) =>
    request<any>('/api/v2/whatsapp/simulate',
      { method: 'POST', body: JSON.stringify(data) }),
  whatsappAttachment: (id: string, data: Record<string, unknown>) =>
    request<any>(`/api/v2/whatsapp/conversations/${id}/attachment`,
      { method: 'POST', body: JSON.stringify(data) }),
  whatsappReplyDecision: (id: string, msgId: string, data: Record<string, unknown>) =>
    request<any>(`/api/v2/whatsapp/conversations/${id}/replies/${msgId}/decision`,
      { method: 'POST', body: JSON.stringify(data) }),
  welcome: (channel='portal') => request<any>(`/api/v2/welcome?channel=${channel}`),
  compliance: () => request<any>('/api/v2/compliance'),
  privacyOverview: () => request<any>('/api/v2/privacy/overview'),
  privacyMe: () => request<any>('/api/v2/privacy/me'),
  privacyConsent: (data: Record<string, unknown>) =>
    request<any>('/api/v2/privacy/consents',
      { method: 'POST', body: JSON.stringify(data) }),
  privacyRequest: (data: Record<string, unknown>) =>
    request<any>('/api/v2/privacy/requests',
      { method: 'POST', body: JSON.stringify(data) }),
  privacyRequestPatch: (id: string, status: string) =>
    request<any>(`/api/v2/privacy/requests/${id}`,
      { method: 'PATCH', body: JSON.stringify({ status }) }),
  privacyExport: (partyId: string) =>
    request<any>(`/api/v2/privacy/parties/${partyId}/export`),
  privacyErase: (partyId: string, confirm: string) =>
    request<any>(`/api/v2/privacy/parties/${partyId}/erase`,
      { method: 'POST', body: JSON.stringify({ confirm }) }),
  privacyRetention: (dryRun: boolean, confirm = '') =>
    request<any>('/api/v2/privacy/retention/execute',
      { method: 'POST', body: JSON.stringify({ dry_run: dryRun, confirm }) }),
  privacyIncident: (data: Record<string, unknown>) =>
    request<any>('/api/v2/privacy/incidents',
      { method: 'POST', body: JSON.stringify(data) }),
  billingRequest: (id: string, data: Record<string, unknown>) =>
    request<any>(`/api/v2/matters/${id}/billing/request`,
      { method: 'POST', body: JSON.stringify(data) }),
  billingSend: (id: string) =>
    request<any>(`/api/v2/billing/${id}/send`, { method: 'POST' }),
  billingConfirm: (id: string) =>
    request<any>(`/api/v2/billing/${id}/confirm`, { method: 'POST' }),
  billingExpire: (id: string) =>
    request<any>(`/api/v2/billing/${id}/expire`, { method: 'POST' }),
  billingReminder: (id: string) =>
    request<any>(`/api/v2/billing/${id}/reminder`, { method: 'POST' }),
  billingInvoice: (id: string, data: Record<string, unknown>) =>
    request<any>(`/api/v2/billing/${id}/invoice`,
      { method: 'PATCH', body: JSON.stringify(data) }),
  jurisprudenceSearch: (data: Record<string, unknown>) =>
    request<Record<string, unknown>>('/api/v2/jurisprudence/search', {
      method: 'POST', body: JSON.stringify(data),
    }),
};
