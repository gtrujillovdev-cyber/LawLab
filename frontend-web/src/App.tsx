import { useCallback, useEffect, useState } from 'react';
import { api, getToken, setToken } from './api';
import Board from './components/Board';
import Clients from './components/Clients';
import Dashboard from './components/Dashboard';
import Login from './components/Login';
import MatterDetail from './components/MatterDetail';
import { AssistantPanel, LegislationSearch } from './components/Assistant';
import { DeadlineCalendar } from './components/Deadlines';
import { ClientPortal, Inbox } from './components/Communications';
import Reports from './components/Reports';
import TriageView from './components/Triage';
import InboxAssistant from './components/InboxAssistant';
import Drafts from './components/Drafts';
import SignQueue from './components/SignQueue';
import Privacy, { PrivacyClient } from './components/Privacy';
import type { Dashboard as Dash, Deadline, Matter, Party, Review, Task, User } from './types';

type View = 'firmar' | 'hoy' | 'plazos' | 'tablero' | 'clientes' | 'legislacion' | 'expediente' | 'mensajes' | 'portal' | 'informes' | 'triaje' | 'asistente' | 'escritos' | 'privacidad';

export default function App() {
  const [user, setUser] = useState<User | null>(null);
  const [view, setView] = useState<View>('firmar');
  const [dash, setDash] = useState<Dash | null>(null);
  const [matters, setMatters] = useState<Matter[]>([]);
  const [parties, setParties] = useState<Party[]>([]);
  const [deadlines, setDeadlines] = useState<Deadline[]>([]);
  const [openId, setOpenId] = useState<string | null>(null);
  const [error, setError] = useState('');
  const [newTitle, setNewTitle] = useState('');
  const [newClient, setNewClient] = useState('');

  const load = useCallback(async (current: User) => {
    const [d, m, dl] = await Promise.all(
      [api.dashboard(), api.matters(), api.deadlines()]);
    setDash(d); setMatters(m); setDeadlines(dl);
    if (current.role !== 'cliente') setParties(await api.parties());
  }, []);

  useEffect(() => {
    if (!getToken()) return;
    api.me().then(async ({ user: u }) => { setUser(u); if (u.role === 'cliente') setView('portal'); await load(u); })
      .catch(() => setToken(null));
  }, [load]);

  if (!user) {
    return <Login onLogin={async (u) => { setUser(u); if (u.role === 'cliente') setView('portal'); await load(u); }} />;
  }

  const open = (id: string) => { setOpenId(id); setView('expediente'); };
  const toggleTask = async (task: Task) => {
    try {
      await api.patchTask(task.id,
        { status: task.status === 'hecha' ? 'pendiente' : 'hecha' });
      await refresh();
    } catch (e) { setError(e instanceof Error ? e.message : 'Error'); }
  };
  const decideReview = async (review: Review, decision: string, note: string) => {
    try {
      await api.decideReview(review.id, decision, note);
      await refresh();
    } catch (e) { setError(e instanceof Error ? e.message : 'Error'); }
  };
  const refresh = () => load(user).catch((e) => setError(String(e)));
  const canWrite = user.role === 'abogado' || user.role === 'equipo';

  const logout = async () => {
    try { await api.logout(); } catch { /* sesión ya caducada */ }
    setToken(null); setUser(null);
  };

  return (
    <div className="shell">
      <header className="topbar">
        <div>
          <strong className="logo">LawLab</strong>
          <span className="muted"> {user.firm_name}</span>
        </div>
        <div className="user-box">
          <span>{user.name} · <em>{user.role}</em></span>
          <button className="ghost" onClick={logout}>Salir</button>
        </div>
      </header>

      <nav className="main-nav">
        {user.role === 'cliente' ? (<>
          <button className={view === 'portal' ? 'nav active' : 'nav'} onClick={() => setView('portal')}>Mi caso</button>
          <button className={view === 'mensajes' ? 'nav active' : 'nav'} onClick={() => setView('mensajes')}>Mensajes{dash?.unread_count ? ` (${dash.unread_count})` : ''}</button>
          <button className={view === 'triaje' ? 'nav active' : 'nav'} onClick={() => setView('triaje')}>Nueva consulta</button>
          <button className={view === 'privacidad' ? 'nav active' : 'nav'} onClick={() => setView('privacidad')}>Privacidad</button>
        </>) : (<>
          <button className={view === 'firmar' ? 'nav active' : 'nav'} onClick={() => setView('firmar')}>Para firmar</button>
          <button className={view === 'asistente' ? 'nav active' : 'nav'} onClick={() => setView('asistente')}>Bandeja</button>
          <button className={view === 'mensajes' ? 'nav active' : 'nav'} onClick={() => setView('mensajes')}>Mensajes{dash?.unread_count ? ` (${dash.unread_count})` : ''}</button>
          <details className="more-nav"><summary>Más</summary>
            <div className="more-menu">
              {([['tablero','Expedientes'],['escritos','Escritos'],['triaje','Triaje de entrada'],
                 ['plazos','Plazos'],['clientes','Clientes'],
                 ['legislacion','Legislación'],['informes','Informes'],['hoy','Resumen del día'],
                 ...((user.role === 'abogado' || user.role === 'administracion')
                   ? [['privacidad','Privacidad'] as const] : [])] as const)
                .map(([v,label]) => (
                  <button key={v} className="nav" onClick={(e) => {
                    setView(v); e.currentTarget.closest('details')?.removeAttribute('open');
                  }}>{label}</button>))}
            </div>
          </details>
        </>)}
      </nav>

      <main className="content">
        {error && <p className="error">{error}</p>}
        {view === 'firmar' && user.role !== 'cliente' && (
          <SignQueue user={user} onOpen={open} onChanged={refresh} />
        )}
        {view === 'portal' && user.role === 'cliente' && (
          <><h1>Mi portal</h1>
          <ClientPortal matters={matters} user={user} onOpen={open}
            unread={dash?.unread_count ?? 0} /></>
        )}
        {view === 'asistente' && user.role !== 'cliente' && (
          <><h1>Bandeja asistente</h1>
          <InboxAssistant user={user} onOpen={open} /></>
        )}
        {view === 'escritos' && user.role !== 'cliente' && (
          <><h1>Escritos para dar OK</h1>
          <Drafts user={user} onOpen={open} /></>
        )}
        {view === 'triaje' && (
          <><h1>Triaje de entrada</h1>
          <TriageView user={user} onOpen={open} onChanged={refresh} /></>
        )}
        {view === 'mensajes' && (
          <><h1>Comunicaciones{dash?.unread_count ? ` (${dash.unread_count} sin leer)` : ''}</h1>
          <Inbox onOpen={open} /></>
        )}
        {view === 'hoy' && (
          <>
            <h1>Hoy en el despacho</h1>
            {dash ? <Dashboard data={dash} user={user} onOpen={open}
                onToggleTask={toggleTask} onDecideReview={decideReview} />
              : <p className="muted">Cargando…</p>}
          </>
        )}
        {view === 'plazos' && (
          <>
            <h1>Calendario de plazos ({deadlines.length})</h1>
            <DeadlineCalendar deadlines={deadlines} onOpen={open} />
          </>
        )}
        {view === 'tablero' && (
          <>
            <h1>Expedientes ({matters.length})</h1>
            {canWrite && (
              <form className="panel inline-form" onSubmit={async (e) => {
                e.preventDefault();
                const matter = await api.createMatter({
                  title: newTitle,
                  client_party_id: newClient || null,
                });
                setNewTitle(''); await refresh(); open(matter.id);
              }}>
                <input placeholder="Título del nuevo expediente" value={newTitle}
                  onChange={(e) => setNewTitle(e.target.value)} required />
                <select value={newClient} onChange={(e) => setNewClient(e.target.value)}>
                  <option value="">Sin cliente</option>
                  {parties.filter((p) => p.kind === 'cliente')
                    .map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
                </select>
                <button className="primary" type="submit">+ Expediente</button>
              </form>
            )}
            <Board matters={matters} onOpen={open} />
          </>
        )}
        {view === 'clientes' && (
          <>
            <h1>Clientes y partes contrarias</h1>
            <Clients parties={parties} canWrite={canWrite || user.role === 'administracion'}
              onCreate={async (data) => { await api.createParty(data); await refresh(); }} />
          </>
        )}
        {view === 'legislacion' && user.role !== 'cliente' && (
          <div className="stack">
            <h1>Legislación y asistente citado</h1>
            <LegislationSearch />
            {(user.role === 'abogado' || user.role === 'equipo') && <AssistantPanel />}
          </div>
        )}
        {view === 'informes' && user.role !== 'cliente' && (
          <><h1>Informe del despacho</h1><Reports /></>
        )}
        {view === 'privacidad' && user.role === 'cliente' && (
          <><h1>Privacidad</h1><PrivacyClient user={user} /></>
        )}
        {view === 'privacidad' && (user.role === 'abogado' || user.role === 'administracion') && (
          <><h1>Privacidad (RGPD)</h1><Privacy /></>
        )}
        {view === 'expediente' && openId && (
          <MatterDetail id={openId} user={user}
            onBack={() => setView('firmar')} onChanged={refresh} />
        )}
      </main>
      <footer className="muted small">
        LawLab triaje de entrada · datos de demostración ficticios · la IA prepara, el abogado decide y firma.
      </footer>
    </div>
  );
}
