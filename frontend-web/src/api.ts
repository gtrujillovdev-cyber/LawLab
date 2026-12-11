export interface CaseFile {
  id: string;
  client_name: string;
  company_name: string;
  matter_type: string;
  status: string;
  start_date: string | null;
  end_date: string | null;
  salary: number | null;
  dismissal_reason: string | null;
  is_disciplinary: boolean | null;
  calculations: {
    daily_salary: number;
    total_days_worked: number;
    improcedente_final: number;
    objetivo_final: number;
  } | null;
  draft: string | null;
  documents?: { id: string; filename: string; kind: string; chars: number }[];
}

export interface ExtractedData {
  start_date: string | null;
  end_date: string | null;
  salary: number | null;
  dismissal_reason: string | null;
  is_disciplinary: boolean | null;
}

async function json<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const body = await res.text();
    throw new Error(body || `Error ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  listCases: () => fetch('/api/v1/cases').then((r) => json<CaseFile[]>(r)),
  createCase: (client_name: string, company_name: string) =>
    fetch('/api/v1/cases', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ client_name, company_name, matter_type: 'despido' }),
    }).then((r) => json<CaseFile>(r)),
  getCase: (id: string) => fetch(`/api/v1/cases/${id}`).then((r) => json<CaseFile>(r)),
  extract: (caseId: string, file: File) => {
    const form = new FormData();
    form.append('files', file);
    return fetch(`/api/v1/pipeline/despido?case_id=${caseId}`, {
      method: 'POST',
      body: form,
    }).then((r) =>
      json<{ extracted_data: ExtractedData; errors: string[]; warnings: string[] }>(r),
    );
  },
  confirm: (caseId: string, data: ExtractedData) =>
    fetch('/api/v1/pipeline/despido/confirm', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...data, case_id: caseId, generate_draft: true }),
    }).then((r) =>
      json<{ calculations: NonNullable<CaseFile['calculations']>; draft: string }>(r),
    ),
};
