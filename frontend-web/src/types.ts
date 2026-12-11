export type Role = 'abogado' | 'equipo' | 'administracion' | 'cliente';

export interface User {
  id: string; firm_id: string; firm_name: string; firm_slug: string;
  email: string; name: string; role: Role; party_id: string | null;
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
  id: string; title: string; kind: string; created_at: string;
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
