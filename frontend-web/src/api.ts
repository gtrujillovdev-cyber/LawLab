import type { Dashboard, Matter, Party, User } from './types';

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
  parties: () => request<Party[]>('/api/v2/parties'),
  createParty: (data: Record<string, unknown>) =>
    request<Party>('/api/v2/parties', { method: 'POST', body: JSON.stringify(data) }),
};
