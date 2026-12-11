import { useCallback, useEffect, useState } from 'react';
import { api } from '../api';
import type { User } from '../types';

const CHANNEL_LABEL: Record<string, string> = {
  whatsapp: 'WhatsApp', email: 'Correo', portal: 'Portal',
};
const KIND_LABEL: Record<string, string> = {
  acceso: 'Acceso / exportación', rectificacion: 'Rectificación',
  supresion: 'Supresión', oposicion: 'Oposición',
};
const day = (iso?: string) => (iso ? iso.slice(0, 10) : '—');

function downloadJson(name: string, data: unknown) {
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }));
  const a = document.createElement('a');
  a.href = url; a.download = name; a.click();
  URL.revokeObjectURL(url);
}

/** Vista cliente: aviso, consentimientos propios y pedir derechos/baja. */
export function PrivacyClient({ user }: { user: User }) {
  const [me, setMe] = useState<any>(null);
  const [error, setError] = useState('');
  const [kind, setKind] = useState('acceso');
  const [detail, setDetail] = useState('');
  const load = useCallback(() => {
    api.privacyMe().then(setMe).catch((e) => setError(String(e)));
  }, []);
  useEffect(load, [load]);
  if (error) return <p className="error">{error}</p>;
  if (!me) return <p className="muted">Cargando privacidad…</p>;
  const act = async (fn: () => Promise<unknown>) => {
    try { await fn(); load(); } catch (e) { setError(String(e)); }
  };
  return (
    <div className="stack">
      <section className="panel">
        <h2>Información sobre sus datos</h2>
        <p>{me.notice}</p>
        <p className="muted small">Versión del aviso: {me.notice_version}</p>
      </section>
      <section className="panel">
        <h2>Cómo le escribimos</h2>
        {Object.keys(CHANNEL_LABEL).map((channel) => {
          const current = me.consents?.current?.find(
            (c: any) => c.channel === channel);
          const granted = current?.status === 'granted';
          return (
            <div className="doc-row" key={channel}>
              <div>
                <strong>{CHANNEL_LABEL[channel]}</strong>
                <p className="muted small">{me.consent_texts[channel]}</p>
                <p className="muted small">
                  {granted ? `Autorizado el ${day(current.created_at)}`
                    : 'Sin autorización vigente: no le escribiremos por aquí.'}
                </p>
              </div>
              <button onClick={() => act(() => api.privacyConsent({
                party_id: user.party_id, channel,
                action: granted ? 'withdrawn' : 'granted',
                proof_channel: 'portal',
              }))}>
                {granted ? 'Darme de baja' : 'Autorizar'}
              </button>
            </div>
          );
        })}
      </section>
      <section className="panel">
        <h2>Pedir un derecho</h2>
        <p className="muted">Responderemos en el plazo de un mes.</p>
        <div className="row">
          <select value={kind} onChange={(e) => setKind(e.target.value)}>
            {Object.entries(KIND_LABEL).map(([k, label]) => (
              <option key={k} value={k}>{label}</option>))}
          </select>
          <input placeholder="Detalle (opcional)" value={detail}
            onChange={(e) => setDetail(e.target.value)} />
          <button className="primary" onClick={() => act(async () => {
            await api.privacyRequest({ kind, detail }); setDetail('');
          })}>Enviar solicitud</button>
        </div>
        {(me.requests ?? []).map((r: any) => (
          <div className="doc-row" key={r.id}>
            <span>{KIND_LABEL[r.kind] ?? r.kind}</span>
            <span className="muted">{r.status} · vence {day(r.due_at)}</span>
          </div>
        ))}
      </section>
    </div>
  );
}

/** Vista despacho (abogado/administración): registro, derechos, retención. */
export default function Privacy() {
  const [ov, setOv] = useState<any>(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [partyId, setPartyId] = useState('');
  const [incident, setIncident] = useState('');
  const [comp, setComp] = useState<any>(null);
  useEffect(() => { api.compliance().then(setComp).catch(() => {}); }, []);
  const load = useCallback(() => {
    api.privacyOverview().then((data) => {
      setOv(data);
      setPartyId((prev) => prev || data.parties?.[0]?.id || '');
    }).catch((e) => setError(String(e)));
  }, []);
  useEffect(load, [load]);
  if (error) return <p className="error">{error}</p>;
  if (!ov) return <p className="muted">Cargando privacidad…</p>;
  const act = async (fn: () => Promise<unknown>, ok: string) => {
    try { await fn(); setNotice(ok); load(); }
    catch (e) { setError(String(e)); }
  };
  const party = ov.parties.find((p: any) => p.id === partyId);
  return (
    <div className="stack">
      {notice && <p className="review-notice">{notice}</p>}
      <section className="panel">
        <h2>Cumplimiento: checklist operativa</h2>
        <p className="muted small">{comp?.notice}</p>
        {(comp?.items ?? []).map((i: any) => (
          <div className="doc-row" key={i.code}>
            <div><strong>{i.title}</strong>
              <p className="muted small">{i.note}</p></div>
            <span className="muted">{i.status}{i.blocking ? ' · bloqueante' : ''}</span>
          </div>
        ))}
      </section>
      <section className="panel">
        <h2>Registro de tratamientos</h2>
        {ov.treatments.map((t: any) => (
          <div className="doc-row" key={t.code}>
            <div>
              <strong>{t.purpose}</strong>
              <p className="muted small">{t.legal_basis}</p>
              <p className="muted small">{t.retention_note} · {t.recipients}</p>
            </div>
            <span className="muted">{t.retention_days} días</span>
          </div>
        ))}
      </section>

      <section className="panel">
        <h2>Cliente: consentimientos, exportación y supresión</h2>
        <select value={partyId} onChange={(e) => setPartyId(e.target.value)}>
          {ov.parties.map((p: any) => (
            <option key={p.id} value={p.id}>{p.name} ({p.kind})</option>))}
        </select>
        {Object.keys(CHANNEL_LABEL).map((channel) => {
          const current = ov.consents.current.find(
            (c: any) => c.party_id === partyId && c.channel === channel);
          const granted = current?.status === 'granted';
          return (
            <div className="doc-row" key={channel}>
              <span>{CHANNEL_LABEL[channel]}: {granted
                ? `opt-in ${day(current.created_at)} vía ${current.proof_channel} (texto ${current.text_version})`
                : 'sin opt-in vigente'}</span>
              <button onClick={() => act(() => api.privacyConsent({
                party_id: partyId, channel,
                action: granted ? 'withdrawn' : 'granted',
                proof_channel: 'despacho',
              }), 'Consentimiento registrado.')}>
                {granted ? 'Registrar baja' : 'Registrar opt-in'}
              </button>
            </div>
          );
        })}
        <div className="row">
          <button onClick={() => act(async () => {
            downloadJson(`lawlab-export-${partyId}.json`,
              await api.privacyExport(partyId));
          }, 'Exportación generada y auditada.')}>Exportar JSON</button>
          <button onClick={() => {
            const confirm = window.prompt(
              `Suprimir/anonimizar a ${party?.name}. Escribe SUPRIMIR:`);
            if (confirm) act(() => api.privacyErase(partyId, confirm),
              'Supresión ejecutada y auditada.');
          }}>Suprimir / anonimizar</button>
        </div>
        <p className="muted small">
          Con expediente cerrado o conservación legal se anonimizan los
          identificadores y quedan solo metadatos mínimos.
        </p>
      </section>

      <section className="panel">
        <h2>Solicitudes de derechos</h2>
        {ov.requests.length === 0 && <p className="muted">Sin solicitudes.</p>}
        {ov.requests.map((r: any) => (
          <div className="doc-row" key={r.id}>
            <span>{KIND_LABEL[r.kind] ?? r.kind} · {r.party_name}
              {r.overdue ? ' · VENCIDA' : ''}</span>
            <span className="row">
              <span className="muted">{r.status} · vence {day(r.due_at)}</span>
              {r.status !== 'completada' && (
                <button onClick={() => act(
                  () => api.privacyRequestPatch(r.id, 'completada'),
                  'Solicitud completada.')}>Completar</button>)}
            </span>
          </div>
        ))}
      </section>

      <section className="panel">
        <h2>Retención</h2>
        {ov.retention_candidates.length === 0
          ? <p className="muted">Sin candidatos a borrado.</p>
          : ov.retention_candidates.map((c: any) => (
            <div className="doc-row" key={c.party_id + c.type}>
              <span>{c.type} {c.reference} — {c.reason}
                {c.legal_hold ? ' (conservación legal: no se ejecuta)' : ''}</span>
            </div>))}
        <div className="row">
          <button onClick={() => act(async () => {
            const res = await api.privacyRetention(true);
            setNotice(`${res.notice} Candidatos: ${res.candidates.length}.`);
          }, '')}>Simular ejecución</button>
          <button onClick={() => {
            const confirm = window.prompt(
              'Ejecutar retención manualmente. Escribe EJECUTAR:');
            if (confirm) act(() => api.privacyRetention(false, confirm),
              'Retención ejecutada y auditada.');
          }}>Ejecutar (manual)</button>
        </div>
      </section>

      <section className="panel">
        <h2>Incidentes de seguridad</h2>
        {ov.incidents.map((i: any) => (
          <div className="doc-row" key={i.id}>
            <span>{i.title} · {i.severity}</span>
            <span className="muted">{i.status} · {day(i.detected_at)}</span>
          </div>
        ))}
        <div className="row">
          <input placeholder="Título del incidente" value={incident}
            onChange={(e) => setIncident(e.target.value)} />
          <button onClick={() => act(async () => {
            await api.privacyIncident({ title: incident }); setIncident('');
          }, 'Incidente registrado.')}>Registrar</button>
        </div>
        <p className="muted small">
          Brecha con riesgo: notificar a la AEPD en 72 h y a los afectados si
          el riesgo es alto. Ver docs/RGPD.md.
        </p>
      </section>

      <section className="panel">
        <h2>Encargados y seguridad</h2>
        {ov.processors.map((p: any) => (
          <div className="doc-row" key={p.name}>
            <div><strong>{p.name}</strong>
              <p className="muted small">{p.purpose} — {p.dpa}</p></div>
          </div>
        ))}
        {ov.security_checks.map((c: any) => (
          <div className="doc-row" key={c.check}>
            <div><strong>{c.check}</strong>
              <p className="muted small">{c.status}</p></div>
          </div>
        ))}
      </section>
    </div>
  );
}
