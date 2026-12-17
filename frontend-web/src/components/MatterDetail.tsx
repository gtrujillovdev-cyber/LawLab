import { useCallback, useEffect, useState } from 'react';
import { api } from '../api';
import { STATUSES, eur, statusColor, statusLabel, type Matter, type User } from '../types';
import { DeadlineCard, TaskList } from './Deadlines';
import { AssistantPanel } from './Assistant';
import { MessageThread } from './Communications';
import Drafts from './Drafts';
import Billing from './Billing';

const TABS = ['Resumen', 'Comunicaciones', 'Plazos y tareas', 'Cronología', 'Documentos', 'Cálculos', 'Escritos', 'Asistente'] as const;

export default function MatterDetail({ id, user, onBack, onChanged }: {
  id: string; user: User; onBack: () => void; onChanged: () => void;
}) {
  const [matter, setMatter] = useState<Matter | null>(null);
  const [tab, setTab] = useState<(typeof TABS)[number]>(user.role === 'cliente' ? 'Comunicaciones' : 'Resumen');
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
      <button className="ghost" onClick={onBack}>← Volver</button>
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
        {TABS.filter((t) => ((t !== 'Asistente' && t !== 'Escritos') || canWrite)
          && (user.role !== 'cliente' || t === 'Comunicaciones' || t === 'Resumen')).map((t) => (
          <button key={t} className={tab === t ? 'tab active' : 'tab'}
            onClick={() => setTab(t)}>{t}</button>
        ))}
      </nav>

      {tab === 'Comunicaciones' && (
        <MessageThread matterId={id} user={user} onChanged={onChanged} />
      )}

      {tab === 'Resumen' && user.role === 'cliente' && (
        <div className="stack">
          <section className="panel stack">
            {(matter.next_steps ?? []).map((s) => <p key={s}>{s}</p>)}
            <p className="muted">Documentos que faltan: {(matter.document_requests ?? [])
              .filter((r) => r.status === 'pendiente').map((r) => r.title).join(', ') || 'ninguno'}</p>
          </section>
          <Billing matterId={id} user={user} billing={matter.billing as never} act={act} />
        </div>
      )}
      {tab === 'Resumen' && user.role !== 'cliente' && (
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
      {tab === 'Resumen' && user.role !== 'cliente' && (
        <Billing matterId={id} user={user} billing={matter.billing as never} act={act} />
      )}

      {tab === 'Plazos y tareas' && (
        <div className="stack">
          <section className="panel stack">
            <h2>Plazo de caducidad del despido</h2>
            {(matter.deadlines ?? []).map((d) =>
              <DeadlineCard key={d.id} deadline={d} />)}
            {(matter.deadlines ?? []).length === 0 &&
              <p className="muted">Sin plazo calculado. Confirma la fecha de
                efectos (y papeleta/acto si los hay): calcula el motor
                determinista, nunca la IA.</p>}
            {(matter.deadlines ?? []).flatMap((d) => d.result.citations)
              .filter((c, i, all) => all.indexOf(c) === i)
              .map((c) => <p key={c} className="muted small">{c}</p>)}
            {canWrite && <DeadlineForm
              initial={matter.deadlines?.[0]}
              onSubmit={(data) => act(() => api.dismissalDeadline(id, data))} />}
          </section>

          <section className="panel stack">
            <h2>Tareas y checklist
              ({(matter.tasks ?? []).filter((t) => t.status === 'pendiente').length}
              {' '}pendientes)</h2>
            <TaskList tasks={matter.tasks ?? []} showMatter={false}
              onToggle={canWrite ? (t) => act(() => api.patchTask(t.id,
                { status: t.status === 'hecha' ? 'pendiente' : 'hecha' })) : undefined} />
            {canWrite && (
              <>
                <button onClick={() => act(() => api.checklistDespido(id))}>
                  Aplicar checklist documental de despido (triaje)
                </button>
                <TaskForm onSubmit={(data) => act(() => api.createTask(id, data))} />
              </>)}
          </section>

          <section className="panel stack">
            <h2>⏳ Revisión del abogado</h2>
            {(matter.reviews ?? []).map((r) => (
              <p key={r.id} className="small">
                <strong>{r.status}</strong>
                {r.requested_by_name && <> · preparado por {r.requested_by_name}</>}
                {r.note && <> · «{r.note}»</>}
                {r.decision_note && <> · decisión: «{r.decision_note}»</>}
              </p>))}
            {(matter.reviews ?? []).length === 0 &&
              <p className="muted">Sin revisiones todavía.</p>}
            {canWrite && <ReviewForm
              onSubmit={(note) => act(() => api.requestReview(id, note))} />}
          </section>
        </div>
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
              <strong>{doc.title}</strong>
              <span className="muted"> {doc.kind} · {doc.visibility === 'cliente' ? 'visible para cliente' : 'interno'}</span>
              <ul>
                {doc.versions.map((v) => (
                  <li key={v.id}>v{v.version} · {v.filename || 'sin nombre'} ·{' '}
                    {v.size_bytes} B · sha256 {v.sha256.slice(0, 10)}… ·{' '}
                    {new Date(v.created_at).toLocaleString('es-ES')}{' '}
                    <button className="text-link" type="button" onClick={() =>
                      act(() => api.downloadDocumentVersion(doc.id, v.version, v.filename || `${doc.title}-v${v.version}`))}>
                      Descargar
                    </button>
                  </li>
                ))}
              </ul>
              {canWrite && (
                <VersionForm
                  onSubmitText={(content) =>
                    act(() => api.addVersion(doc.id, { filename: 'nueva-version.txt', content_text: content }))}
                  onSubmitFile={(file) => act(() => api.uploadDocumentVersion(doc.id, file))} />
              )}
            </article>
          ))}
          {(matter.documents ?? []).length === 0 && <p className="muted">Sin documentos.</p>}
          {canWrite && (
            <DocumentForm
              onSubmitText={(data) => act(() => api.addDocument(id, data))}
              onSubmitFile={(file, title, visibility) =>
                act(() => api.uploadDocument(id, file, '', visibility, title))} />
          )}
        </section>
      )}

      {tab === 'Escritos' && canWrite && <Drafts user={user} matterId={id} />}
      {tab === 'Asistente' && canWrite && <AssistantPanel matterId={id} />}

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
              {(c.result.warnings ?? []).map((w) => <p key={w} className="warn">{w}</p>)}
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

function DocumentForm({ onSubmitText, onSubmitFile }: {
  onSubmitText: (d: Record<string, unknown>) => void;
  onSubmitFile: (file: File, title: string, visibility: string) => void;
}) {
  const [title, setTitle] = useState('');
  const [content, setContent] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [visibility, setVisibility] = useState<'interno' | 'cliente'>('interno');
  return (
    <form className="form" onSubmit={(e) => {
      e.preventDefault();
      if (file) {
        onSubmitFile(file, title, visibility);
        setFile(null); setTitle(''); setContent('');
        return;
      }
      onSubmitText({ title, kind: 'otro', filename: 'documento.txt', content_text: content, visibility });
      setTitle(''); setContent('');
    }}>
      <h3>Añadir documento</h3>
      <input placeholder="Título del documento" value={title}
        onChange={(e) => setTitle(e.target.value)} required={!file} />
      <label>Archivo (PDF, imagen, DOCX… máx. 15 MB)
        <input type="file" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
      </label>
      {!file && (
        <textarea placeholder="O pega texto/nota documental (si no adjuntas archivo)"
          value={content} onChange={(e) => setContent(e.target.value)} />
      )}
      <label>Visibilidad
        <select value={visibility} onChange={(e) => setVisibility(e.target.value as 'interno' | 'cliente')}>
          <option value="interno">Interno del despacho</option>
          <option value="cliente">Visible para el cliente en su portal</option>
        </select>
      </label>
      <button className="primary" type="submit" disabled={!file && !title.trim()}>
        {file ? 'Subir archivo como v1' : 'Guardar como v1'}
      </button>
    </form>
  );
}

function VersionForm({ onSubmitText, onSubmitFile }: {
  onSubmitText: (content: string) => void;
  onSubmitFile: (file: File) => void;
}) {
  const [content, setContent] = useState('');
  const [file, setFile] = useState<File | null>(null);
  return (
    <form className="inline-form" onSubmit={(e) => {
      e.preventDefault();
      if (file) { onSubmitFile(file); setFile(null); return; }
      if (!content.trim()) return;
      onSubmitText(content); setContent('');
    }}>
      <input type="file" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
      {!file && (
        <input placeholder="O texto de la nueva versión" value={content}
          onChange={(e) => setContent(e.target.value)} />
      )}
      <button type="submit" disabled={!file && !content.trim()}>Nueva versión</button>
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


function DeadlineForm({ initial, onSubmit }: {
  initial?: { effects_date: string; papeleta_date: string | null;
              conciliation_date: string | null };
  onSubmit: (d: Record<string, unknown>) => void;
}) {
  const [effects, setEffects] = useState(initial?.effects_date ?? '');
  const [papeleta, setPapeleta] = useState(initial?.papeleta_date ?? '');
  const [acto, setActo] = useState(initial?.conciliation_date ?? '');
  const [confirmed, setConfirmed] = useState(false);
  return (
    <form className="form" onSubmit={(e) => {
      e.preventDefault();
      onSubmit({ effects_date: effects, papeleta_date: papeleta || null,
                 conciliation_date: acto || null, confirmed });
    }}>
      <h3>{initial ? 'Actualizar fechas del plazo' : 'Calcular plazo'}</h3>
      <label>Fecha de efectos del despido
        <input type="date" value={effects} required
          onChange={(e) => setEffects(e.target.value)} />
      </label>
      <label>Fecha de la papeleta de conciliación (si se presentó)
        <input type="date" value={papeleta}
          onChange={(e) => setPapeleta(e.target.value)} />
      </label>
      <label>Fecha del acto de conciliación (si se celebró)
        <input type="date" value={acto} onChange={(e) => setActo(e.target.value)} />
      </label>
      <label className="check">
        <input type="checkbox" checked={confirmed}
          onChange={(e) => setConfirmed(e.target.checked)} />
        Confirmo estas fechas (revisión humana; pendiente de validación por Rafael)
      </label>
      <button className="primary" type="submit" disabled={!confirmed || !effects}>
        Calcular plazo (20 días hábiles)
      </button>
    </form>
  );
}

function TaskForm({ onSubmit }: { onSubmit: (d: Record<string, unknown>) => void }) {
  const [title, setTitle] = useState('');
  const [role, setRole] = useState('equipo');
  const [due, setDue] = useState('');
  return (
    <form className="form" onSubmit={(e) => {
      e.preventDefault();
      onSubmit({ title, assignee_role: role, due_date: due || null });
      setTitle(''); setDue('');
    }}>
      <h3>Nueva tarea</h3>
      <input placeholder="Título (p. ej. Pedir nóminas de 2025)" value={title}
        onChange={(e) => setTitle(e.target.value)} required />
      <label>Responsable (rol)
        <select value={role} onChange={(e) => setRole(e.target.value)}>
          <option value="equipo">Equipo</option>
          <option value="abogado">Abogado</option>
          <option value="administracion">Administración</option>
        </select>
      </label>
      <label>Vence (opcional)
        <input type="date" value={due} onChange={(e) => setDue(e.target.value)} />
      </label>
      <button className="primary" type="submit">Añadir tarea</button>
    </form>
  );
}

function ReviewForm({ onSubmit }: { onSubmit: (note: string) => void }) {
  const [note, setNote] = useState('');
  return (
    <form className="inline-form" onSubmit={(e) => {
      e.preventDefault(); onSubmit(note); setNote('');
    }}>
      <input placeholder="Nota para el abogado (qué está listo)"
        value={note} onChange={(e) => setNote(e.target.value)} />
      <button className="primary" type="submit">⏳ Listo para revisión</button>
    </form>
  );
}
