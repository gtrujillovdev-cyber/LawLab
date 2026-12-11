import { useCallback, useEffect, useState } from 'react';
import { api } from '../api';
import { STATUSES, eur, statusColor, statusLabel, type Matter, type User } from '../types';

const TABS = ['Resumen', 'Cronología', 'Documentos', 'Cálculos'] as const;

export default function MatterDetail({ id, user, onBack, onChanged }: {
  id: string; user: User; onBack: () => void; onChanged: () => void;
}) {
  const [matter, setMatter] = useState<Matter | null>(null);
  const [tab, setTab] = useState<(typeof TABS)[number]>('Resumen');
  const [error, setError] = useState('');
  const canWrite = user.role === 'abogado' || user.role === 'equipo';

  const load = useCallback(async () => {
    try { setMatter(await api.matter(id)); }
    catch (e) { setError(e instanceof Error ? e.message : 'Error'); }
  }, [id]);
  useEffect(() => { load(); }, [load]);

  const act = async (fn: () => Promise<unknown>) => {
    setError('');
    try { await fn(); await load(); onChanged(); }
    catch (e) { setError(e instanceof Error ? e.message : 'Error'); }
  };

  if (!matter) return <p className="muted">{error || 'Cargando expediente…'}</p>;

  return (
    <div className="stack">
      <button className="ghost" onClick={onBack}>← Volver al tablero</button>
      <section className="panel matter-head">
        <div>
          <span className="ref">{matter.reference}</span>
          <h2>{matter.title}</h2>
          <p className="muted">
            {matter.client_name ?? 'Sin cliente'}
            {matter.opposing_name ? ` · contra ${matter.opposing_name}` : ''}
            {matter.responsible_name ? ` · Responsable: ${matter.responsible_name}` : ''}
          </p>
        </div>
        <span className="chip big-chip" style={{ background: statusColor(matter.status) }}>
          {statusLabel(matter.status)}
        </span>
      </section>
      {error && <p className="error">{error}</p>}

      <nav className="tabs">
        {TABS.map((t) => (
          <button key={t} className={tab === t ? 'tab active' : 'tab'}
            onClick={() => setTab(t)}>{t}</button>
        ))}
      </nav>

      {tab === 'Resumen' && (
        <section className="panel stack">
          <p>{matter.summary || 'Sin resumen todavía.'}</p>
          <div className="facts">
            <div><span>Materia</span><strong>{matter.matter_type}</strong></div>
            <div><span>Documentos</span><strong>{matter.document_count}</strong></div>
            <div><span>Actuaciones</span><strong>{matter.activity_count}</strong></div>
            <div><span>Equipo</span>
              <strong>{matter.team.map((t) => t.name).join(', ') || '—'}</strong></div>
          </div>
          {canWrite && (
            <label className="inline">Mover a estado
              <select value={matter.status}
                onChange={(e) => act(() => api.patchMatter(id, { status: e.target.value }))}>
                {STATUSES.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
              </select>
            </label>
          )}
        </section>
      )}

      {tab === 'Cronología' && (
        <section className="panel stack">
          <ol className="timeline">
            {(matter.activities ?? []).map((a) => (
              <li key={a.id}>
                <span className="dot" style={{ background: statusColor(matter.status) }} />
                <div>
                  <strong>{a.title}</strong>
                  <span className="muted"> {new Date(a.occurred_at).toLocaleString('es-ES')}
                    {a.user_name ? ` · ${a.user_name}` : ''} · {a.kind}</span>
                  {a.detail && <p className="muted">{a.detail}</p>}
                </div>
              </li>
            ))}
          </ol>
          {canWrite && <ActivityForm onSubmit={(data) => act(() => api.addActivity(id, data))} />}
        </section>
      )}

      {tab === 'Documentos' && (
        <section className="panel stack">
          {(matter.documents ?? []).map((doc) => (
            <article key={doc.id} className="doc">
              <strong>📄 {doc.title}</strong>
              <span className="muted"> {doc.kind}</span>
              <ul>
                {doc.versions.map((v) => (
                  <li key={v.id}>v{v.version} · {v.filename || 'sin nombre'} ·{' '}
                    {v.size_bytes} B · sha256 {v.sha256.slice(0, 10)}… ·{' '}
                    {new Date(v.created_at).toLocaleString('es-ES')}</li>
                ))}
              </ul>
              <VersionForm onSubmit={(content) =>
                act(() => api.addVersion(doc.id, { filename: 'nueva-version.txt', content_text: content }))} />
            </article>
          ))}
          {(matter.documents ?? []).length === 0 && <p className="muted">Sin documentos.</p>}
          <DocumentForm onSubmit={(data) => act(() => api.addDocument(id, data))} />
        </section>
      )}

      {tab === 'Cálculos' && (
        <section className="panel stack">
          {(matter.calculations ?? []).map((c) => (
            <article key={c.id} className="calc">
              <strong>Indemnización por despido</strong>
              <span className="muted"> {c.inputs.start_date} → {c.inputs.end_date} ·{' '}
                {eur(c.inputs.monthly_salary)}/mes · salario diario {eur(c.result.daily_salary)}</span>
              <div className="facts">
                <div><span>Improcedente</span><strong>{eur(c.result.improcedente.final)}</strong></div>
                <div><span>Objetivo</span><strong>{eur(c.result.objetivo.final)}</strong></div>
                <div><span>Meses pre/post 2012</span>
                  <strong>{c.result.months_pre_reform} / {c.result.months_post_reform}</strong></div>
              </div>
              {(c.result.warnings ?? []).map((w) => <p key={w} className="warn">⚠️ {w}</p>)}
            </article>
          ))}
          {(matter.calculations ?? []).length === 0 &&
            <p className="muted">Sin cálculos guardados. El cálculo exige datos confirmados.</p>}
          {canWrite && <SeveranceForm onSubmit={(data) => act(() => api.severance(id, data))} />}
        </section>
      )}
    </div>
  );
}

function ActivityForm({ onSubmit }: { onSubmit: (d: Record<string, unknown>) => void }) {
  const [title, setTitle] = useState('');
  const [detail, setDetail] = useState('');
  return (
    <form className="form" onSubmit={(e) => {
      e.preventDefault(); onSubmit({ kind: 'nota', title, detail }); setTitle(''); setDetail('');
    }}>
      <h3>Nueva actuación</h3>
      <input placeholder="Título (p. ej. Llamada con el cliente)" value={title}
        onChange={(e) => setTitle(e.target.value)} required />
      <textarea placeholder="Detalle" value={detail} onChange={(e) => setDetail(e.target.value)} />
      <button className="primary" type="submit">Añadir a la cronología</button>
    </form>
  );
}

function DocumentForm({ onSubmit }: { onSubmit: (d: Record<string, unknown>) => void }) {
  const [title, setTitle] = useState('');
  const [content, setContent] = useState('');
  return (
    <form className="form" onSubmit={(e) => {
      e.preventDefault();
      onSubmit({ title, kind: 'otro', filename: 'documento.txt', content_text: content });
      setTitle(''); setContent('');
    }}>
      <h3>Añadir documento</h3>
      <input placeholder="Título del documento" value={title}
        onChange={(e) => setTitle(e.target.value)} required />
      <textarea placeholder="Texto del documento (demo; subida de archivos en fase 2)"
        value={content} onChange={(e) => setContent(e.target.value)} />
      <button className="primary" type="submit">Guardar como v1</button>
    </form>
  );
}

function VersionForm({ onSubmit }: { onSubmit: (content: string) => void }) {
  const [content, setContent] = useState('');
  return (
    <form className="inline-form" onSubmit={(e) => {
      e.preventDefault(); onSubmit(content); setContent('');
    }}>
      <input placeholder="Texto de la nueva versión" value={content}
        onChange={(e) => setContent(e.target.value)} required />
      <button type="submit">Nueva versión</button>
    </form>
  );
}

function SeveranceForm({ onSubmit }: { onSubmit: (d: Record<string, unknown>) => void }) {
  const [start, setStart] = useState('2015-01-01');
  const [end, setEnd] = useState('2026-01-01');
  const [salary, setSalary] = useState('2250');
  const [confirmed, setConfirmed] = useState(false);
  return (
    <form className="form" onSubmit={(e) => {
      e.preventDefault();
      onSubmit({ start_date: start, end_date: end,
        monthly_salary: Number(salary), confirmed });
    }}>
      <h3>Calcular indemnización (módulo despido)</h3>
      <label>Fecha de inicio
        <input type="date" value={start} onChange={(e) => setStart(e.target.value)} required />
      </label>
      <label>Fecha de despido
        <input type="date" value={end} onChange={(e) => setEnd(e.target.value)} required />
      </label>
      <label>Salario bruto mensual (€)
        <input type="number" min="1" step="0.01" value={salary}
          onChange={(e) => setSalary(e.target.value)} required />
      </label>
      <label className="check">
        <input type="checkbox" checked={confirmed}
          onChange={(e) => setConfirmed(e.target.checked)} />
        Confirmo que estos datos son correctos (revisión humana)
      </label>
      <button className="primary" type="submit" disabled={!confirmed}>
        Calcular y guardar en el expediente
      </button>
    </form>
  );
}
