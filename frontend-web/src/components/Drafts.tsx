import { useCallback, useEffect, useState } from 'react';
import { api } from '../api';
import type { User } from '../types';

type Draft = {
  id: string; matter_id: string; kind: string; kind_label: string;
  status: string; current_version: number; body: string;
  versions: { version: number; note: string }[];
};

export default function Drafts({ user, matterId, onOpen }: {
  user: User; matterId?: string; onOpen?: (id: string) => void;
}) {
  const [drafts, setDrafts] = useState<Draft[]>([]);
  const [selected, setSelected] = useState<Draft | null>(null);
  const [body, setBody] = useState('');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const load = useCallback(async () => {
    setDrafts(matterId ? await api.matterDrafts(matterId) : await api.drafts());
  }, [matterId]);
  useEffect(() => { load().catch((e) => setError(String(e))); }, [load]);

  const act = async (fn: () => Promise<unknown>, msg: string) => {
    try { await fn(); setNotice(msg); setSelected(null); await load(); }
    catch (e) { setError(e instanceof Error ? e.message : 'Error'); }
  };

  return (
    <div className="stack">
      <section className="panel stack">
        <h2>✍️ Escritos para leer y dar OK
          ({drafts.filter((d) => d.status === 'para_ok').length})</h2>
        <p className="muted small">Demanda, papeleta y reclamación desde
          plantillas limpias, con [PENDIENTE] lo no confirmado y citas.
          Nada se presenta ni se envía solo.</p>
        {matterId && (
          <div><button className="primary" onClick={() => act(
            () => api.generateDrafts(matterId),
            'Escritos generados para revisión.')}>
            Generar escritos de primera instancia
          </button></div>)}
      </section>
      {error && <p className="error">{error}</p>}
      {notice && <p className="muted">{notice}</p>}
      <div className="two-col">
        <section className="stack">
          {drafts.map((draft) => (
            <article key={draft.id} className="matter-card">
              <button className="ghost" onClick={() => {
                setSelected(draft); setBody(draft.body);
              }}>
                {draft.status === 'para_ok' ? '🟠' : '✅'} {draft.kind_label}
              </button>
              <p className="muted small">{draft.status} · v{draft.current_version}</p>
            </article>
          ))}
          {!drafts.length && <p className="muted">Sin escritos todavía.</p>}
        </section>
        <section className="panel stack">
          {selected ? (<>
            <h3>{selected.kind_label} · v{selected.current_version}</h3>
            <textarea rows={22} value={body}
              onChange={(e) => setBody(e.target.value)} />
            <div className="inline-form">
              {user.role === 'abogado' && selected.status === 'para_ok' && (<>
                <button className="primary" onClick={() => act(
                  () => api.decideDraft(selected.id,
                    { decision: 'aprobar', edited_body: body }),
                  'Escrito aprobado. Presentación externa pendiente.')}>
                  ✅ Dar OK
                </button>
                <button className="ghost" onClick={() => act(
                  () => api.decideDraft(selected.id, { decision: 'rechazar' }),
                  'Escrito rechazado.')}>Rechazar</button>
              </>)}
              {selected.status === 'para_ok' && (
                <button className="ghost" onClick={() => act(
                  () => api.decideDraft(selected.id,
                    { decision: 'editar', edited_body: body }),
                  'Nueva versión guardada.')}>Guardar edición</button>)}
              {(['md', 'docx', 'pdf'] as const).map((format) => (
                <button key={format} className="ghost" onClick={() => act(
                  () => api.exportDraft(selected.id, format),
                  `Exportado ${format.toUpperCase()}.`)}>
                  {format.toUpperCase()}
                </button>))}
              {onOpen && !matterId && (
                <button className="ghost"
                  onClick={() => onOpen(selected.matter_id)}>
                  Abrir expediente
                </button>)}
            </div>
            <p className="muted small">Versiones: {selected.versions
              .map((v) => `v${v.version}`).join(', ')}</p>
          </>) : <p className="muted">Elige un escrito para leerlo.</p>}
        </section>
      </div>
    </div>
  );
}
