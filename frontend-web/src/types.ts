export type Role = 'abogado' | 'equipo' | 'administracion' | 'cliente';

export interface User {
  id: string; firm_id: string; firm_name: string; firm_slug: string;
  email: string; name: string; role: Role; party_id: string | null;
  is_platform_admin?: number;
}

export interface Party {
  id: string; kind: 'cliente' | 'contraria'; name: string;
  email: string; phone: string; notes: string; matter_count?: number;
}

export interface Matter {
  id: string; reference: string; title: string; matter_type: string;
  status: string; client_party_id: string | null; opposing_party_id: string | null;
  responsible_user_id: string | null; summary: string;
  client_name: string | null; opposing_name: string | null;
  responsible_name: string | null; document_count: number; activity_count: number;
  team: { id: string; name: string; role: string }[];
  created_at: string; updated_at: string;
  activities?: Activity[]; documents?: MatterDocument[]; calculations?: Calculation[];
  deadlines?: Deadline[]; tasks?: Task[]; reviews?: Review[];
  document_requests?: DocumentRequest[]; next_steps?: string[]; unread_count?: number;
  billing?: {
    first_consultation_free: boolean; unlocked: boolean; next_step: string;
    active_payment?: Record<string, unknown> | null;
    latest_payment?: Record<string, unknown> | null;
  };
}

export interface Activity {
  id: string; kind: string; title: string; detail: string;
  occurred_at: string; user_name: string | null;
  reference?: string; matter_title?: string;
}

export interface DocVersion {
  id: string; version: number; filename: string; sha256: string;
  size_bytes: number; created_at: string;
}

export interface MatterDocument {
  id: string; title: string; kind: string; visibility?: string; created_at: string;
  updated_at: string; versions: DocVersion[];
}

export interface Calculation {
  id: string; kind: string; created_at: string;
  inputs: { start_date: string; end_date: string; monthly_salary: number };
  result: {
    daily_salary: number; months_pre_reform: number; months_post_reform: number;
    improcedente: { final: number; is_capped: boolean };
    objetivo: { final: number; is_capped: boolean };
    warnings?: string[];
  };
}

export interface Dashboard {
  by_status: Record<string, number>; total_matters: number;
  waiting_review: Matter[]; recent_matters: Matter[]; recent_activity: Activity[];
  upcoming_deadlines: Deadline[]; pending_tasks: Task[];
  my_pending_tasks: Task[]; review_queue: Review[]; holidays_note: string;
  unread_messages?: Message[]; unread_count?: number;
}

export const STATUSES: { id: string; label: string; color: string }[] = [
  { id: 'intake', label: 'Entrada', color: '#64748b' },
  { id: 'estudio', label: 'Estudio', color: '#2563eb' },
  { id: 'revision', label: 'Revisión abogado', color: '#d97706' },
  { id: 'conciliacion', label: 'Conciliación', color: '#7c3aed' },
  { id: 'demanda', label: 'Demanda', color: '#dc2626' },
  { id: 'cerrado', label: 'Cerrado', color: '#16a34a' },
];

export const statusLabel = (id: string) =>
  STATUSES.find((s) => s.id === id)?.label ?? id;
export const statusColor = (id: string) =>
  STATUSES.find((s) => s.id === id)?.color ?? '#64748b';

export const eur = (n: number) =>
  n.toLocaleString('es-ES', { style: 'currency', currency: 'EUR' });

// --- Fase 2: plazos, tareas, revisión ---
export type SemaphoreLevel = 'vencido' | 'critico' | 'proximo' | 'ok';

export interface Deadline {
  id: string; matter_id: string; reference: string; matter_title: string;
  kind: string; effects_date: string; papeleta_date: string | null;
  conciliation_date: string | null; confirmed: number; rule_version: string;
  demanda_deadline: string; papeleta_deadline: string; state: string;
  semaphore: { level: SemaphoreLevel; business_days_remaining: number;
               calendar_days_remaining: number };
  result: {
    citations: string[]; warnings: string[]; resume_date: string | null;
    suspension_cap_date: string | null;
    business_days_consumed: number | null;
    business_days_remaining_at_suspension: number | null;
  };
}

export interface Task {
  id: string; matter_id: string; reference: string; matter_title: string;
  title: string; detail: string; assignee_user_id: string | null;
  assignee_name: string | null; assignee_role: string;
  status: 'pendiente' | 'hecha'; due_date: string | null; source: string;
}

export interface Review {
  id: string; matter_id: string; reference: string; matter_title: string;
  note: string; status: 'pendiente' | 'aprobada' | 'devuelta';
  requested_by_name: string | null; decided_by_name: string | null;
  decision_note: string; created_at: string;
}

export interface Holiday {
  id: string; date: string; name: string; scope: string; source: string;
}

export const SEMAPHORE: Record<SemaphoreLevel, { label: string; color: string }> = {
  vencido: { label: 'Vencido', color: '#dc2626' },
  critico: { label: 'Crítico', color: '#ea580c' },
  proximo: { label: 'Próximo', color: '#d97706' },
  ok: { label: 'En plazo', color: '#16a34a' },
};

export const DEADLINE_STATE: Record<string, string> = {
  sin_papeleta: 'Sin papeleta: presentar antes del vencimiento',
  suspendido: 'Suspendido por conciliación',
  reanudado_tras_acto: 'Reanudado tras el acto de conciliación',
  reanudado_sin_acto: 'Reanudado sin acto (15 días hábiles, LRJS 65.1)',
  papeleta_fuera_de_plazo: 'Papeleta fuera de plazo: revisión urgente',
};

export const fmtDate = (iso: string | null) =>
  iso ? new Date(`${iso}T12:00:00`).toLocaleDateString('es-ES',
    { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' }) : '—';

// --- Fase 3: asistente citado ---
export interface KnowledgeHit {
  source_type: string; norm_id?: string; article_key?: string;
  citation: string; citation_label?: string; title: string;
  excerpt: string; source_url: string; score: number;
}
export interface AssistantClaim {
  text: string; citation_label: string; citation: string;
  source_url: string; source_type: string;
}
export interface AssistantAnswer {
  answered: boolean; question: string; text: string;
  claims: AssistantClaim[];
  sources: { citation_label: string; citation: string; source_url: string; source_type: string }[];
  confirmed_facts: string[]; interpretation_note?: string;
  unverified_judgments: unknown[]; jurisprudence_status: string;
  review_notice: string; method: string;
  internal_status: { ingested: boolean; note: string };
  legislation_index: Record<string, number>;
}
export interface KnowledgeStatus {
  legislation_index: Record<string, number>;
  norms: Record<string, string>;
  internal: { ingested: boolean; note: string };
  review_notice: string;
}

// --- Fase 4: portal cliente y comunicaciones ---
export interface Message {
  id: string; matter_id: string; sender_user_id: string; sender_role: string;
  sender_name: string; body: string; template_key: string; created_at: string;
  read: boolean | number; reference?: string; matter_title?: string;
}
export interface DocumentRequest {
  id: string; matter_id: string; title: string; detail: string;
  status: 'pendiente' | 'recibido'; created_at: string;
}
export interface InboxItem {
  matter_id: string; reference: string; title: string; status: string;
  client_name: string | null; unread_count: number;
  last_message: { body: string; created_at: string; sender_role: string } | null;
}

export interface FirmReport {
  total_matters: number; by_status: Record<string, number>;
  by_responsible: Record<string, number>;
  deadlines_overdue: { reference: string; demanda_deadline: string }[];
  deadlines_upcoming_14d: { reference: string; demanda_deadline: string }[];
  tasks_pending: number; tasks_overdue: number; reviews_pending: number;
  document_requests_pending: number;
  cycle_days_avg: Record<string, number | null>; cycle_note: string;
  audit_last_30d: Record<string, number>;
  fees: { entries: number; minutes_total: number;
          amount_cents_by_status: Record<string, number> };
}

// --- Triaje de entrada ---
export interface TriageAnalysis {
  category: string; category_label: string; urgency: string;
  classification: { confidence: string; scores: Record<string, number> };
  flags: { key: string; label: string; evidence: string[] }[];
  facts: { company: string | null; event_date: string | null;
           chronology_proposed: { date: string; event: string }[] };
  deadline_potential: { demanda_deadline: string; papeleta_deadline: string;
    semaphore: { level: string }; warnings: string[]; confirmed: boolean } | null;
  missing_documents: string[]; next_questions: string[];
  legal: { status: string; claims: { text: string; citation: string;
           source_url: string; source_type: string }[] };
  summary: string; draft_reply: string; client_ack: string; review_notice: string;
}
export interface Triage {
  id: string; status: string; matter_id: string | null;
  reference?: string; matter_title?: string; client_name?: string | null;
  category?: string; urgency?: string; created_at: string;
  analysis?: TriageAnalysis; client_ack?: string;
  missing_documents?: string[]; next_steps?: string[];
}
