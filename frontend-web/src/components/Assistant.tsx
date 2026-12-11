import { useEffect, useState } from 'react';
import { api } from '../api';
import type { AssistantAnswer, KnowledgeHit } from '../types';

export function ReviewNotice() {
  return (
    <p className="review-notice">
      ⚠️ <strong>Revisión humana obligatoria:</strong> borrador de trabajo citado;
      el abogado decide y firma. Nada se envía ni se presenta solo.
    </p>
  );
}

function HitCard({ hit }: { hit: KnowledgeHit }) {
  return (
    <article className="source-card">
      <strong>{hit.title}</strong>
      <p className="small">{hit.excerpt}</p>
      <p className="small muted">
        {hit.source_url
          ? <a href={hit.source_url} target="_blank" rel="noreferrer">{hit.citation}</a>
          : hit.citation}
      </p>
    </article>
  );
}

export function LegislationSearch() {
  const [query, setQuery] = useState('');
  const [hits, setHits] = useState<KnowledgeHit[]>([]);
  const [internal, setInternal] = useState<KnowledgeHit[]>([]);
  const [note, setNote] = useState('');
  const [error, setError] = useState('');
  const [searched, setSearched] = useState(false);

  useEffect(() => {
    api.knowledgeStatus()
      .then((s) => setNote(
        `Índice BOE: ${Object.entries(s.legislation_index)
          .map(([id, n]) => `${s.norms[id] ?? id}: ${n} artículos`).join(' · ')}. `
        + s.internal.note))
      .catch(() => setNote(''));
  }, []);

  const search = async () => {
    setError('');
    try {
      const res = await api.knowledgeSearch(query);
      setHits(res.legislation); setInternal(res.internal); setSearched(true);
    } catch (e) { setError(e instanceof Error ? e.message : 'Error'); }
  };

  return (
    <div className="stack">
      <ReviewNotice />
      {note && <p className="muted small">{note}</p>}
      <form className="panel form" onSubmit={(e) => { e.preventDefault(); search(); }}>
        <label>Buscar en la legislación (BOE por artículo)
          <input placeholder="p. ej. indemnización despido improcedente, o art. 56 ET"
            value={query} onChange={(e) => setQuery(e.target.value)} required />
        </label>
        <button className="primary" type="submit">🔎 Buscar con cita</button>
      </form>
      {error && <p className="error">{error}</p>}
      {searched && hits.length === 0 && internal.length === 0 && (
        <p className="warn">Sin resultados en las fuentes ingeridas. No se inventa nada.</p>
      )}
      {hits.map((hit) => <HitCard key={hit.citation} hit={hit} />)}
      {internal.length > 0 && <h2>Conocimiento interno del despacho</h2>}
      {internal.map((hit) => <HitCard key={hit.citation} hit={hit} />)}
    </div>
  );
}

export function AssistantPanel({ matterId }: { matterId?: string }) {
  const [question, setQuestion] = useState('');
  const [withJurisprudence, setWithJurisprudence] = useState(false);
  const [answer, setAnswer] = useState<AssistantAnswer | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const ask = async () => {
    setBusy(true); setError('');
    try {
      setAnswer(await api.assistantAsk({
        question, matter_id: matterId ?? null,
        include_jurisprudence: withJurisprudence,
      }));
    } catch (e) { setError(e instanceof Error ? e.message : 'Error'); }
    finally { setBusy(false); }
  };

  return (
    <section className="panel stack assistant">
      <h2>🤖 Asistente jurídico citado</h2>
      <ReviewNotice />
      <p className="muted small">
        Responde solo desde fuentes recuperadas: legislación BOE por artículo,
        conocimiento interno del despacho y jurisprudencia verificada en CENDOJ.
        Sin fuente suficiente, lo dice y no responde de memoria.
      </p>
      <form className="form" onSubmit={(e) => { e.preventDefault(); ask(); }}>
        <label>Pregunta jurídica
          <textarea placeholder="p. ej. ¿Qué indemnización corresponde por despido improcedente?"
            value={question} onChange={(e) => setQuestion(e.target.value)} required />
        </label>
        <label className="check">
          <input type="checkbox" checked={withJurisprudence}
            onChange={(e) => setWithJurisprudence(e.target.checked)} />
          Buscar jurisprudencia en CENDOJ (consulta anonimizada, sin datos del cliente)
        </label>
        <button className="primary" type="submit" disabled={busy || question.trim().length < 8}>
          {busy ? 'Buscando fuentes…' : 'Preguntar con citas'}
        </button>
      </form>
      {error && <p className="error">{error}</p>}
      {answer && (
        <div className="stack">
          {answer.confirmed_facts.length > 0 && (
            <div className="facts-box">
              <h3>Hechos confirmados del expediente (no los afirma la IA)</h3>
              <ul>{answer.confirmed_facts.map((f) => <li key={f}>{f}</li>)}</ul>
            </div>
          )}
          <div className="facts-box">
            <h3>Interpretación desde fuentes citadas</h3>
            {!answer.answered && <p className="warn">{answer.text}</p>}
            {answer.claims.map((claim) => (
              <p key={claim.citation_label + claim.text.slice(0, 24)} className="claim">
                {claim.text}{' '}
                {claim.source_url
                  ? <a className="citation" href={claim.source_url}
                      target="_blank" rel="noreferrer">[{claim.citation_label}]</a>
                  : <span className="citation">[{claim.citation_label}]</span>}
              </p>
            ))}
            {answer.interpretation_note && (
              <p className="muted small">{answer.interpretation_note}</p>)}
          </div>
          {answer.unverified_judgments.length > 0 && (
            <p className="warn">
              {answer.unverified_judgments.length} sentencia(s) NO VERIFICADA(S):
              no citables como apoyo.
            </p>
          )}
          <p className="muted small">
            Jurisprudencia: {answer.jurisprudence_status}. {answer.internal_status.note}
          </p>
          <ReviewNotice />
        </div>
      )}
    </section>
  );
}
