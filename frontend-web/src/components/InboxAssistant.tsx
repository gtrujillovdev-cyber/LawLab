import { useCallback, useEffect, useState } from 'react';
import { api } from '../api';
import type { User } from '../types';

type Item = {
  id: string; channel: string; sender_name: string; sender_email: string;
  subject: string; body: string; intent: string; intent_label: string;
  urgency: string; status: string; matter_id: string | null;
  proposal: {
    summary_lines: string[]; reply_draft: string; next_step: string;
    analysis?: { legal?: { claims?: { text: string; citation: string }[] };
                 flags?: { label: string }[] } | null;
  };
};
type Digest = { para_firmar: number; by_urgency: Record<string, number> };

const ICON: Record<string, string> = {
  critica: '', alta: '', media: '', baja: '',
};

export default function InboxAssistant({ user, onOpen }: {
  user: User; onOpen: (id: string) => void;
}) {
  const [items, setItems] = useState<Item[]>([]);
  const [digest, setDigest] = useState<Digest | null>(null);
  const [selected, setSelected] = useState<Item | null>(null);
  const [reply, setReply] = useState('');
  const [form, setForm] = useState({ sender_name: '', sender_email: '',
    subject: '', body: '', channel: 'email' });
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [paste, setPaste] = useState('');
  const [eml, setEml] = useState('');
  const [consent, setConsent] = useState(false);

  const load = useCallback(async () => {
    const [list, dig] = await Promise.all([api.inbox(), api.inboxDigest()]);
    setItems(list); setDigest(dig);
  }, []);
  useEffect(() => { load().catch((e) => setError(String(e))); }, [load]);

  const act = async (fn: () => Promise<unknown>, msg: string) => {
    try { await fn(); setNotice(msg); setSelected(null); await load(); }
    catch (e) { setError(e instanceof Error ? e.message : 'Error'); }
  };

  return (
    <div className="stack">
      <section className="panel stack">
        <h2>Digest de hoy: {digest?.para_firmar ?? 0} para firmar</h2>
        <p className="muted">
          {Object.entries(digest?.by_urgency ?? {})
            .map(([u, n]) => `${ICON[u] ?? ''} ${u}: ${n}`).join(' · ')
            || 'Bandeja vacía. Simula la entrada de mensajes de clientes.'}
        </p>
        <p className="muted small">El asistente ingiere, tria y propone.
          Nada se envía hasta que el abogado firma.</p>
        <label>
          <input type="checkbox" checked={consent}
            onChange={(e) => setConsent(e.target.checked)} />{' '}
          El cliente recibió la bienvenida y aceptó expresamente antes de
          contar su caso o enviar documentos.
        </label>
        <div>
          <button className="primary" onClick={() => act(
            () => api.inboxSimulate(), 'Mensajes simulados ingeridos.')}>
            ▶ Simular mensajes entrantes
          </button>
        </div>
      </section>

      <form className="panel form" onSubmit={(e) => {
        e.preventDefault();
        act(() => api.inboxImport({ ...form, consent_confirmed: consent }), 'Mensaje ingerido y triado.');
        setForm({ ...form, subject: '', body: '' });
      }}>
        <h3>Ingerir mensaje (email / portal / import)</h3>
        <div className="inline-form">
          <input placeholder="Nombre" value={form.sender_name}
            onChange={(e) => setForm({ ...form, sender_name: e.target.value })} />
          <input placeholder="Correo" value={form.sender_email}
            onChange={(e) => setForm({ ...form, sender_email: e.target.value })} />
          <select value={form.channel}
            onChange={(e) => setForm({ ...form, channel: e.target.value })}>
            <option value="email">Email</option>
            <option value="portal">Portal</option>
            <option value="import">Import</option>
          </select>
        </div>
        <input placeholder="Asunto" value={form.subject}
          onChange={(e) => setForm({ ...form, subject: e.target.value })} />
        <textarea placeholder="Mensaje del cliente…" rows={4} required
          value={form.body}
          onChange={(e) => setForm({ ...form, body: e.target.value })} />
        <button className="primary" type="submit">Ingerir y triar</button>
      </form>


      <form className="panel form" onSubmit={(e) => {
        e.preventDefault();
        act(() => api.inboxPaste({ text: paste, channel: 'whatsapp', consent_confirmed: consent }),
          'Pegado ingerido y triado.');
        setPaste('');
      }}>
        <h3>Pegar mensaje (WhatsApp / correo / texto)</h3>
        <textarea placeholder="Pega aquí el mensaje del cliente…" rows={4}
          required value={paste} onChange={(e) => setPaste(e.target.value)} />
        <button className="primary" type="submit">Ingerir pegado y triar</button>
      </form>

      <form className="panel form" onSubmit={(e) => {
        e.preventDefault();
        act(() => api.inboxEmailImport(eml, consent),
          'Correo clasificado: consulta a triaje o descartable revisable.');
        setEml('');
      }}>
        <h3>Importar correo (.eml o texto)</h3>
        <input type="file" accept=".eml,.txt" onChange={async (e) => {
          const f = e.target.files?.[0];
          if (f) setEml(await f.text());
        }} />
        <textarea placeholder="…o pega el correo completo" rows={4}
          required value={eml} onChange={(e) => setEml(e.target.value)} />
        <button className="primary" type="submit">Clasificar correo</button>
      </form>

      {error && <p className="error">{error}</p>}
      {notice && <p className="muted">{notice}</p>}

      <div className="two-col">
        <section className="stack">
          {items.map((item) => (
            <article key={item.id} className="matter-card">
              <button className="ghost" onClick={() => {
                setSelected(item); setReply(item.proposal.reply_draft);
              }}>
                {ICON[item.urgency]} {item.intent_label} · {item.status}
              </button>
              <p><strong>{item.subject || '(sin asunto)'}</strong></p>
              <p className="muted small">{item.sender_name} · {item.channel}</p>
              {item.proposal.summary_lines.map((line) => (
                <p key={line} className="muted small">{line}</p>))}
            </article>
          ))}
        </section>

        <section className="panel stack">
          {selected ? (<>
            <h3>{selected.intent_label} — propuesta para firmar</h3>
            <p className="muted">{selected.body}</p>
            {selected.proposal.analysis?.flags?.map((f) => (
              <span key={f.label} className="chip">{f.label}</span>))}
            <p><strong>Siguiente paso:</strong> {selected.proposal.next_step}</p>
            {selected.proposal.analysis?.legal?.claims?.slice(0, 4)
              .map((c) => (
                <p key={c.citation} className="muted small">
                  {c.citation}</p>))}
            <label>Respuesta inicial propuesta
              <textarea rows={7} value={reply}
                onChange={(e) => setReply(e.target.value)} />
            </label>
            <div className="inline-form">
              {user.role === 'abogado' && selected.status === 'para_firmar' && (<>
                <button className="primary" onClick={() => act(
                  () => api.inboxDecision(selected.id,
                    { decision: 'firmar', edited_reply: reply }),
                  'Firmado. Queda en el expediente; no se ha enviado fuera.')}>
                  Firmar
                </button>
                <button className="ghost" onClick={() => act(
                  () => api.inboxDecision(selected.id,
                    { decision: 'rechazar' }), 'Propuesta rechazada.')}>
                  Rechazar
                </button>
              </>)}
              {selected.status === 'para_firmar' && (
                <button className="ghost" onClick={() => act(
                  () => api.inboxDecision(selected.id,
                    { decision: 'editar', edited_reply: reply }),
                  'Edición guardada para firma.')}>
                  Guardar edición
                </button>)}
              {selected.status === 'descartable' && (
                <button className="ghost" onClick={() => act(
                  () => api.inboxRestore(selected.id),
                  'Recuperado a la cola para firmar.')}>
                  Recuperar (era consulta)
                </button>)}
              {selected.matter_id && (
                <button className="ghost"
                  onClick={() => onOpen(selected.matter_id!)}>
                  Abrir expediente
                </button>)}
            </div>
          </>) : <p className="muted">Elige un mensaje para ver la propuesta.</p>}
        </section>
      </div>
    </div>
  );
}
