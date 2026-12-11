import { useCallback, useEffect, useState } from 'react';
import { api } from '../api';
import { fmtDate, type Triage, type User } from '../types';

const CATEGORIES = [
  ['', 'No lo sé / que lo clasifique LawLab'],
  ['despido', 'Despido'], ['cantidad', 'Salarios / cantidad'],
  ['incapacidad', 'Baja / incapacidad'], ['modificacion', 'Cambio de condiciones'],
  ['acoso_igualdad', 'Acoso / igualdad'], ['convenio_contrato', 'Convenio / contrato'],
] as const;

const URGENCY: Record<string, string> = {
  critica: '#dc2626', alta: '#ea580c', media: '#d97706', baja: '#16a34a',
};

export default function TriageView({ user, onOpen, onChanged }: {
  user: User; onOpen: (id: string) => void; onChanged: () => void;
}) {
  const [rows, setRows] = useState<Triage[]>([]);
  const [selected, setSelected] = useState<Triage | null>(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [form, setForm] = useState({
    narrative: '', category: '', company: '', client_name: '',
    event_date: '', start_date: '', monthly_salary: '',
    available_documents: '',
  });
  const isClient = user.role === 'cliente';
  const [consent, setConsent] = useState(false);
  const [welcome, setWelcome] = useState<any>(null);
  useEffect(() => { api.welcome('portal').then(setWelcome).catch(() => {}); }, []);

  const load = useCallback(async () => {
    const data = await api.triages();
    setRows(data);
    setSelected((prev) => data.find((r) => r.id === prev?.id) ?? data[0] ?? null);
  }, []);
  useEffect(() => { load().catch((e) => setError(String(e))); }, [load]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setError(''); setNotice('');
    try {
      const created = await api.createTriage({
        narrative: form.narrative, category: form.category,
        company: form.company, client_name: form.client_name,
        event_date: form.event_date || null, start_date: form.start_date || null,
        monthly_salary: form.monthly_salary ? Number(form.monthly_salary) : null,
        consent_accepted: consent, channel: 'portal',
        available_documents: form.available_documents.split(',')
          .map((s) => s.trim()).filter(Boolean),
      });
      setNotice(isClient
        ? (created.client_ack ?? 'Consulta recibida.')
        : 'Consulta triada y en cola de revisión del abogado.');
      setForm({ ...form, narrative: '' });
      await load(); onChanged();
    } catch (err) { setError(err instanceof Error ? err.message : 'Error'); }
  };

  const decide = async (decision: string) => {
    if (!selected) return;
    try {
      const updated = await api.decideTriage(selected.id, { decision });
      setSelected(updated); await load(); onChanged();
      setNotice(decision === 'convertir'
        ? 'Expediente asignado en estudio, con tareas de triaje.'
        : `Triaje ${updated.status}.`);
    } catch (err) { setError(err instanceof Error ? err.message : 'Error'); }
  };

  const a = selected?.analysis;
  return (
    <div className="stack">
      {error && <p className="error">{error}</p>}
      {notice && <p className="panel">{notice}</p>}
      <form className="panel form" onSubmit={submit}>
        <h2>{isClient ? 'Cuéntenos qué ha pasado' : 'Nueva consulta (triaje de entrada)'}</h2>
        <p className="muted small">
          {isClient
            ? 'El despacho revisará su consulta. Esto no es todavía una valoración jurídica de su caso.'
            : 'LawLab clasifica, detecta banderas y plazo potencial, cita la legislación y deja la ficha en revisión. No responde al cliente con criterio.'}
        </p>
        {!isClient && (
          <label>Nombre del cliente
            <input value={form.client_name} required
              onChange={(e) => setForm({ ...form, client_name: e.target.value })} />
          </label>
        )}
        <label>Relato libre
          <textarea required minLength={20} value={form.narrative}
            placeholder="Ej.: Me han despedido estando de baja, recibí la carta el… y me deben…"
            onChange={(e) => setForm({ ...form, narrative: e.target.value })} />
        </label>
        <div className="two-col">
          <label>Materia (si la sabe)
            <select value={form.category}
              onChange={(e) => setForm({ ...form, category: e.target.value })}>
              {CATEGORIES.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
            </select>
          </label>
          <label>Empresa
            <input value={form.company}
              onChange={(e) => setForm({ ...form, company: e.target.value })} />
          </label>
          <label>Fecha del hecho / despido
            <input type="date" value={form.event_date}
              onChange={(e) => setForm({ ...form, event_date: e.target.value })} />
          </label>
          <label>Fecha de inicio en la empresa
            <input type="date" value={form.start_date}
              onChange={(e) => setForm({ ...form, start_date: e.target.value })} />
          </label>
          <label>Salario mensual aprox. (€)
            <input type="number" min="0" step="any" value={form.monthly_salary}
              onChange={(e) => setForm({ ...form, monthly_salary: e.target.value })} />
          </label>
          <label>Documentación que ya tiene (separada por comas)
            <input value={form.available_documents} placeholder="carta de despido, nóminas"
              onChange={(e) => setForm({ ...form, available_documents: e.target.value })} />
          </label>
        </div>
        <section className="panel stack">
          <h3>Bienvenida y consentimiento previo</h3>
          <p className="small" style={{ whiteSpace: 'pre-wrap' }}>
            {welcome?.welcome ?? 'Antes de recoger su relato necesitamos su autorización expresa.'}
          </p>
          <label>
            <input type="checkbox" checked={consent}
              onChange={(e) => setConsent(e.target.checked)} />{' '}
            {isClient ? 'Acepto expresamente' : 'El cliente ha aceptado expresamente (ACEPTO)'}
          </label>
        </section>
        <button className="primary" type="submit" disabled={!consent}>
          {isClient ? 'Acepto y envío mi consulta' : 'Triar consulta con consentimiento'}
        </button>
      </form>

      <section className="panel stack">
        <h2>{isClient ? 'Mis consultas' : `Cola de triaje (${rows.length})`}</h2>
        {rows.length === 0 && <p className="muted">Sin consultas todavía.</p>}
        <div className="card-grid">
          {rows.map((r) => (
            <button key={r.id} className="matter-card" onClick={() => setSelected(r)}>
              <strong>{r.reference ?? 'Consulta'} · {r.analysis?.category_label ?? 'En revisión'}</strong>
              <span className="chip" style={{ background: URGENCY[r.urgency ?? 'media'] }}>
                {r.urgency ?? r.status}
              </span>
              <span className="muted small">{r.client_name ?? ''} {r.status}</span>
            </button>
          ))}
        </div>
      </section>

      {selected && isClient && (
        <section className="panel stack">
          <h2>Su consulta {selected.reference}</h2>
          <p>{selected.client_ack}</p>
          <h3>Documentos que faltan</h3>
          <ul>{(selected.missing_documents ?? []).map((d) => <li key={d}>{d}</li>)}</ul>
          <h3>Próximos pasos</h3>
          <ul>{(selected.next_steps ?? []).map((s) => <li key={s}>{s}</li>)}</ul>
          {selected.matter_id && (
            <button className="primary" onClick={() => onOpen(selected.matter_id!)}>
              Ir a mi expediente
            </button>
          )}
        </section>
      )}

      {selected && !isClient && a && (
        <section className="panel stack">
          <h2>Ficha de triaje · {selected.reference}</h2>
          <p><span className="chip" style={{ background: URGENCY[a.urgency] }}>
            urgencia {a.urgency}</span> <strong>{a.category_label}</strong>
            {' '}· confianza {a.classification.confidence} · {selected.status}</p>
          <p>{a.summary}</p>
          {a.flags.length > 0 && (<>
            <h3>Banderas de riesgo / nulidad</h3>
            <ul>{a.flags.map((f) => <li key={f.key}><strong>{f.label}</strong>
              <span className="muted small"> ({f.evidence.join(', ')})</span></li>)}</ul>
          </>)}
          {a.deadline_potential && (
            <p><strong>Plazo potencial sin confirmar:</strong> papeleta/demanda
              hasta {fmtDate(a.deadline_potential.demanda_deadline)} ·
              semáforo {a.deadline_potential.semaphore.level}.
              <span className="muted small"> {a.deadline_potential.warnings.join(' ')}</span></p>
          )}
          <div className="two-col">
            <div><h3>Documentos que faltan</h3>
              <ul>{a.missing_documents.map((d) => <li key={d}>{d}</li>)}</ul></div>
            <div><h3>Preguntas siguientes</h3>
              <ul>{a.next_questions.map((q) => <li key={q}>{q}</li>)}</ul></div>
          </div>
          <h3>Cronología propuesta</h3>
          <ul>{a.facts.chronology_proposed.map((c, i) =>
            <li key={i}>{fmtDate(c.date)} — {c.event}</li>)}</ul>
          <h3>Legislación citada ({a.legal.status})</h3>
          {a.legal.claims.length === 0
            ? <p className="muted">Sin fuente suficiente: no se afirma nada jurídico.</p>
            : <ul>{a.legal.claims.map((c, i) => (
                <li key={i}>{c.text} — {c.source_url
                  ? <a href={c.source_url} target="_blank" rel="noreferrer">{c.citation}</a>
                  : c.citation}</li>))}</ul>}
          <h3>Borrador de respuesta / preguntas (interno)</h3>
          <pre style={{ whiteSpace: 'pre-wrap' }}>{a.draft_reply}</pre>
          <p className="muted small">{a.review_notice}</p>
          {(user.role === 'abogado' || user.role === 'equipo') && (
            <div className="inline-form">
              <button className="primary" onClick={() => decide('convertir')}>
                Convertir en expediente asignado
              </button>
              <button onClick={() => decide('aprobar')}>Aprobar</button>
              <button onClick={() => decide('rechazar')}>Rechazar</button>
              {selected.matter_id && (
                <button className="ghost" onClick={() => onOpen(selected.matter_id!)}>
                  Abrir expediente
                </button>
              )}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
