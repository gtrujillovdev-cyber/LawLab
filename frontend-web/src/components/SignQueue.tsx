import { useCallback, useEffect, useState } from 'react';
import { api } from '../api';
import { fmtDate, type Triage, type User } from '../types';

type Draft = { id: string; matter_id: string; kind_label: string; status: string;
  current_version: number; body: string };
const URG: Record<string, number> = { critica: 0, alta: 1, media: 2, baja: 3 };

export default function SignQueue({ user, onOpen, onChanged }: {
  user: User; onOpen: (id: string) => void; onChanged: () => void;
}) {
  const [rows, setRows] = useState<Triage[]>([]);
  const [drafts, setDrafts] = useState<Draft[]>([]);
  const [sel, setSel] = useState<Triage | null>(null);
  const [reply, setReply] = useState('');
  const [openDraft, setOpenDraft] = useState<Draft | null>(null);
  const [draftBody, setDraftBody] = useState('');
  const [error, setError] = useState(''); const [notice, setNotice] = useState('');
  const [convs, setConvs] = useState<any[]>([]);
  const [simBody, setSimBody] = useState('Hola, me han despedido estando de baja y me deben dos meses de salarios. ¿Qué puedo hacer?');

  const load = useCallback(async () => {
    const [t, d, c] = await Promise.all([api.triages(), api.drafts(),
      api.whatsappConversations().catch(() => [])]);
    setConvs(c);
    const pending = t.filter((r) => r.status === 'pendiente_revision')
      .sort((a, b) => (URG[a.urgency ?? 'media'] - URG[b.urgency ?? 'media'])
        || String(a.analysis?.deadline_potential?.demanda_deadline ?? '9999')
          .localeCompare(String(b.analysis?.deadline_potential?.demanda_deadline ?? '9999')));
    setRows(pending); setDrafts(d.filter((x: Draft) => x.status === 'para_ok'));
  }, []);
  useEffect(() => { load().catch((e) => setError(String(e))); }, [load]);

  const pick = (r: Triage) => { setSel(r); setReply(r.analysis?.draft_reply ?? ''); setOpenDraft(null); };
  const act = async (fn: () => Promise<unknown>, msg: string) => {
    try { await fn(); setNotice(msg); setSel(null); await load(); onChanged(); }
    catch (e) { setError(e instanceof Error ? e.message : 'Error'); }
  };
  const a = sel?.analysis;
  const myDrafts = sel ? drafts.filter((d) => d.matter_id === sel.matter_id) : [];
  const conv = sel ? convs.find((c) => c.matter_id === sel.matter_id) : null;

  if (sel && a) return (
    <article className="case-sheet">
      <button className="text-link" onClick={() => setSel(null)}>← Para firmar</button>
      <p className="kicker">{a.category_label} · urgencia {sel.urgency}</p>
      <h1>{sel.client_name ?? sel.matter_title}</h1>
      {a.deadline_potential && <p className="deadline-line">Plazo potencial de demanda:
        <strong> {fmtDate(a.deadline_potential.demanda_deadline)}</strong>
        <span className="muted"> (sin confirmar)</span></p>}
      {error && <p className="error">{error}</p>}

      <section><h2>Qué pasó</h2><p className="lede">{a.summary}</p>
        {a.flags.length > 0 && <p className="risk">Riesgo: {a.flags.map((f) => f.label).join(' · ')}</p>}
      </section>
      <section><h2>Qué propone LawLab</h2>
        <p>{a.next_questions.length
          ? `Pedir ${a.missing_documents.length} documento(s), resolver ${a.next_questions.length} pregunta(s) y seguir el procedimiento de ${a.category_label.toLowerCase()} con los escritos ya redactados.`
          : `Seguir el procedimiento de ${a.category_label.toLowerCase()} con los escritos ya redactados.`}</p>
        {a.next_questions.length > 0 && <ul>{a.next_questions.map((q) => <li key={q}>{q}</li>)}</ul>}
      </section>
      <section><h2>Respuesta para el cliente</h2>
        <textarea rows={6} value={reply} onChange={(e) => setReply(e.target.value)} />
      </section>
      <section><h2>Escritos listos ({myDrafts.length})</h2>
        {myDrafts.map((d) => (
          <div key={d.id} className="doc-row">
            <span>{d.kind_label} <span className="muted">v{d.current_version}</span></span>
            <button className="text-link" onClick={() => { setOpenDraft(d); setDraftBody(d.body); }}>Leer</button>
          </div>))}
        {!myDrafts.length && <p className="muted">Sin escritos generados para este caso.</p>}
        {openDraft && <>
          <textarea rows={18} value={draftBody} onChange={(e) => setDraftBody(e.target.value)} />
          <div className="actions">
            <button className="btn" onClick={() => act(
              () => api.decideDraft(openDraft.id, { decision: 'editar', edited_body: draftBody }),
              'Nueva versión guardada.')}>Guardar edición</button>
            {user.role === 'abogado' && <button className="btn primary" onClick={() => act(
              () => api.decideDraft(openDraft.id, { decision: 'aprobar', edited_body: draftBody }),
              'Escrito aprobado. Presentación externa pendiente.')}>Aprobar escrito</button>}
            {(['pdf', 'docx', 'md'] as const).map((fmt) => (
              <button key={fmt} className="btn" type="button" onClick={() =>
                api.exportDraft(openDraft.id, fmt)
                  .then(() => setNotice(`Exportado ${fmt.toUpperCase()}.`))
                  .catch((e) => setError(e instanceof Error ? e.message : 'Error'))}>
                {fmt.toUpperCase()}
              </button>
            ))}
          </div></>}
      </section>
      {a.missing_documents.length > 0 && <section><h2>Documentos que faltan</h2>
        <ul>{a.missing_documents.map((d) => <li key={d}>{d}</li>)}</ul></section>}
      {conv && <section><h2>WhatsApp · {conv.state_label}</h2>
        <p className="muted">{conv.window.open
          ? 'Ventana de 24 h abierta: respuesta libre aprobada.'
          : 'Fuera de ventana: solo plantilla aprobada.'}
          {' '}Documentación {conv.checklist_progress.received}/{conv.checklist_progress.total}.</p>
        <ul>{conv.checklist.map((c: any) => <li key={c.id}>
          {c.status === 'recibido' ? 'Recibido' : 'Pendiente'} · {c.title}
          {c.proposed?.fecha_documento ? ` · dato propuesto ${c.proposed.fecha_documento} (sin confirmar)` : ''}
        </li>)}</ul>
        <div className="queue">{conv.messages.map((m: any) => (
          <p key={m.id} className="muted">
            {m.direction === 'in' ? 'Cliente' : `LawLab (${m.status})`}: {m.body}
            {m.direction === 'out' && m.status === 'borrador' && user.role === 'abogado' &&
              <button className="text-link" onClick={() => act(
                () => api.whatsappReplyDecision(conv.id, m.id, { decision: 'aprobar' }),
                'Respuesta aprobada en simulación. No se ha enviado nada.')}> Aprobar</button>}
          </p>))}</div>
        {conv.checklist_progress.pending.length > 0 &&
          <button className="btn" onClick={() => act(
            () => api.whatsappAttachment(conv.id, {
              filename: 'documento-ficticio.pdf',
              checklist_title: conv.checklist_progress.pending[0],
              text: 'Documento ficticio de simulación. Fecha 10/12/2026.' }),
            'Adjunto simulado recibido y checklist actualizada.')}>
            Simular adjunto del cliente</button>}
      </section>}
      <details className="citations"><summary>Fundamentos citados</summary>
        {a.legal.claims.map((c, i) => <p key={i}>{c.text} <em>{c.citation}</em></p>)}
        {!a.legal.claims.length && <p className="muted">Sin fuente suficiente.</p>}
      </details>
      <div className="actions sticky-actions">
        <button className="btn primary" onClick={() => act(
          () => api.decideTriage(sel.id, {
            decision: 'convertir',
            edits: reply.trim() ? { draft_reply: reply.trim() } : {},
          }),
          'Aprobado: expediente en estudio con tareas y respuesta guardada.')}>Aprobar</button>
        <button className="btn" onClick={() => sel.matter_id && onOpen(sel.matter_id)}>Editar en expediente</button>
        <button className="btn danger" onClick={() => act(
          () => api.decideTriage(sel.id, { decision: 'rechazar' }), 'Consulta rechazada.')}>Rechazar</button>
      </div>
    </article>
  );

  return (
    <section>
      <p className="kicker">Bores y Cía · revisión del abogado</p>
      <h1>Para firmar</h1>
      <p className="lede muted">{rows.length
        ? `${rows.length} caso(s) preparados por LawLab, ordenados por urgencia y plazo. Una decisión cada vez.`
        : 'Nada pendiente de firma.'}</p>
      {error && <p className="error">{error}</p>}
      {notice && <p className="notice">{notice}</p>}
      <div className="queue">
        {rows.map((r) => {
          const n = drafts.filter((d) => d.matter_id === r.matter_id).length;
          return (
            <article key={r.id} className="queue-card">
              <div>
                <p className="kicker">{r.analysis?.category_label} · urgencia {r.urgency}</p>
                <h2>{r.client_name ?? r.matter_title}</h2>
                <p className="muted">{r.analysis?.deadline_potential
                  ? `Plazo potencial: ${fmtDate(r.analysis.deadline_potential.demanda_deadline)}`
                  : 'Sin plazo calculado'}
                  {r.analysis?.flags.length ? ` · Riesgo: ${r.analysis.flags.map((f) => f.label).join(', ')}` : ''}
                  {n ? ` · ${n} escrito(s) listo(s)` : ''}</p>
              </div>
              <button className="btn primary" onClick={() => pick(r)}>Revisar y firmar</button>
            </article>);
        })}
      </div>
      <details className="citations" style={{ marginTop: '2rem' }}>
        <summary>Simulador WhatsApp entrante (solo demo)</summary>
        <p className="muted">Sin número real ni envíos: entra, se tria, pide
          documentación paso a paso y deja respuestas para firmar.</p>
        <textarea rows={3} value={simBody}
          onChange={(e) => setSimBody(e.target.value)} />
        <button className="btn" type="button" onClick={() => act(
          () => api.whatsappSimulate({ body: simBody, opt_in: true }),
          'WhatsApp simulado: conversación y checklist creadas.')}>
          Recibir mensaje simulado</button>
      </details>
    </section>
  );
}
