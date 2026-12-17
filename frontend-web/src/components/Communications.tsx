import { useCallback, useEffect, useState } from 'react';
import { api } from '../api';
import { fmtDate, statusColor, statusLabel, type InboxItem, type Matter, type Message, type User } from '../types';

export function MessageThread({ matterId, user, onChanged }: {
  matterId: string; user: User; onChanged?: () => void;
}) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [body, setBody] = useState('');
  const [doc, setDoc] = useState('');
  const [error, setError] = useState('');
  const staff = user.role !== 'cliente';
  const load = useCallback(async () => {
    try { setMessages(await api.messages(matterId)); onChanged?.(); }
    catch (e) { setError(e instanceof Error ? e.message : 'Error'); }
  }, [matterId, onChanged]);
  useEffect(() => { load(); }, [load]);
  const act = async (fn: () => Promise<unknown>) => {
    setError('');
    try { await fn(); setBody(''); setDoc(''); await load(); }
    catch (e) { setError(e instanceof Error ? e.message : 'Error'); }
  };
  return (
    <section className="panel stack">
      <h2>Comunicaciones</h2>
      {error && <p className="error">{error}</p>}
      <div className="chat">
        {messages.map((m) => (
          <article key={m.id} className={m.sender_user_id === user.id ? 'bubble mine' : 'bubble'}>
            <strong>{m.sender_name}</strong>
            <span className="muted small"> · {m.sender_role} · {new Date(m.created_at).toLocaleString('es-ES')}
              {!m.read && m.sender_user_id !== user.id ? ' · nuevo' : ''}</span>
            <p>{m.body}</p>
          </article>
        ))}
        {messages.length === 0 && <p className="muted">Sin mensajes todavía.</p>}
      </div>
      <form className="stack" onSubmit={(e) => { e.preventDefault(); act(() => api.sendMessage(matterId, body)); }}>
        <textarea value={body} onChange={(e) => setBody(e.target.value)} required
          placeholder={staff ? 'Mensaje al cliente…' : 'Mensaje a su despacho…'} rows={3} />
        <button className="primary" type="submit">Enviar mensaje</button>
      </form>
      {staff && (
        <div className="stack">
          <div className="inline-form">
            <input value={doc} onChange={(e) => setDoc(e.target.value)}
              placeholder="Documento a pedir (p. ej. últimas 3 nóminas)" />
            <button disabled={!doc.trim()} onClick={() =>
              act(() => api.templateMessage(matterId, 'peticion_documentos', doc))}>
              Pedir documento</button>
            <button onClick={() => act(() => api.templateMessage(matterId, 'acuse'))}>
              Enviar acuse</button>
          </div>
        </div>
      )}
    </section>
  );
}

export function Inbox({ onOpen }: { onOpen: (id: string) => void }) {
  const [items, setItems] = useState<InboxItem[]>([]);
  useEffect(() => { api.communications().then(setItems).catch(() => setItems([])); }, []);
  return (
    <div className="stack">
      {items.map((i) => (
        <button key={i.matter_id} className="matter-card" onClick={() => onOpen(i.matter_id)}>
          <span className="card-meta"><strong>{i.reference}</strong>
            <span className="chip" style={{ background: statusColor(i.status) }}>{statusLabel(i.status)}</span>
            {i.unread_count > 0 && <span className="badge">{i.unread_count} sin leer</span>}</span>
          <strong>{i.title}</strong>
          <span className="muted">{i.client_name ?? ''}</span>
          {i.last_message && <span className="muted small">{i.last_message.body}</span>}
        </button>
      ))}
      {items.length === 0 && <p className="muted">Sin comunicaciones todavía.</p>}
    </div>
  );
}

export function ClientPortal({ matters, user, onOpen, unread }: {
  matters: Matter[]; user: User; onOpen: (id: string) => void; unread: number;
}) {
  return (
    <div className="stack">
      <section className="panel stack">
        <h2>Hola, {user.name}</h2>
        <p className="muted">Este es su portal: estado de sus expedientes, documentos
          que faltan y mensajes con su despacho. No sustituye el consejo de su abogado.</p>
        {unread > 0 && <p><span className="badge">{unread} mensaje(s) sin leer</span></p>}
      </section>
      {matters.map((m) => <ClientMatter key={m.id} id={m.id} user={user} onOpen={onOpen} />)}
      {matters.length === 0 && <p className="muted">Sin expedientes todavía.</p>}
    </div>
  );
}

function ClientMatter({ id, user, onOpen }: { id: string; user: User; onOpen: (id: string) => void }) {
  const [m, setM] = useState<Matter | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [requestId, setRequestId] = useState('');
  const [error, setError] = useState('');
  const load = useCallback(() => { api.matter(id).then(setM).catch(() => {}); }, [id]);
  useEffect(load, [load]);
  if (!m) return <section className="panel muted">Cargando expediente…</section>;
  const pending = (m.document_requests ?? []).filter((r) => r.status === 'pendiente');
  return (
    <section className="panel stack">
      <div className="card-meta">
        <strong>{m.reference}</strong>
        <span className="chip" style={{ background: statusColor(m.status) }}>{statusLabel(m.status)}</span>
        {(m.unread_count ?? 0) > 0 && <span className="badge">{m.unread_count} sin leer</span>}
      </div>
      <h3>{m.title}</h3>
      {(m.next_steps ?? []).map((s) => <p key={s}>{s}</p>)}
      {(m.deadlines ?? []).map((d) => (
        <p key={d.id} className="muted">Fecha límite procesal: <strong>{fmtDate(d.demanda_deadline)}</strong></p>
      ))}
      <h4>Documentos que faltan ({pending.length})</h4>
      {pending.map((r) => <p key={r.id}>• {r.title}</p>)}
      {pending.length === 0 && <p className="muted">No falta ningún documento solicitado.</p>}
      <form className="stack" onSubmit={async (e) => {
        e.preventDefault(); if (!file) return; setError('');
        try { await api.uploadDocument(id, file, requestId); setFile(null); load(); }
        catch (err) { setError(err instanceof Error ? err.message : 'Error'); }
      }}>
        <select value={requestId} onChange={(e) => setRequestId(e.target.value)}>
          <option value="">Subida libre</option>
          {pending.map((r) => <option key={r.id} value={r.id}>{r.title}</option>)}
        </select>
        <input type="file" onChange={(e) => setFile(e.target.files?.[0] ?? null)} required />
        <button className="primary" type="submit" disabled={!file}>Subir documento</button>
        {error && <p className="error">{error}</p>}
      </form>
      <h4>Sus documentos ({(m.documents ?? []).length})</h4>
      {(m.documents ?? []).map((d) => {
        const latest = d.versions[0];
        return (
          <p key={d.id} className="small">
            {d.title} · v{latest?.version ?? 1} · {latest?.filename}{' '}
            {latest && (
              <button className="text-link" type="button" onClick={() =>
                api.downloadDocumentVersion(d.id, latest.version, latest.filename || d.title)
                  .catch((err) => setError(err instanceof Error ? err.message : 'Error'))}>
                Descargar
              </button>
            )}
          </p>
        );
      })}
      <button onClick={() => onOpen(id)}>Ver mensajes del expediente</button>
      <span className="muted small">Usuario: {user.email}</span>
    </section>
  );
}
