import { STATUSES, type Dashboard as Dash } from '../types';
import { MatterCard } from './Board';

export default function Dashboard({ data, onOpen }: {
  data: Dash; onOpen: (id: string) => void;
}) {
  return (
    <div className="stack">
      <section className="semaphores" aria-label="Semáforo del despacho">
        {STATUSES.map((s) => (
          <div key={s.id} className="semaphore">
            <span className="dot big-dot" style={{ background: s.color }} />
            <strong>{data.by_status[s.id] ?? 0}</strong>
            <span>{s.label}</span>
          </div>
        ))}
      </section>

      <section className="panel">
        <h2>⏳ Esperando revisión del abogado ({data.waiting_review.length})</h2>
        {data.waiting_review.length === 0
          ? <p className="muted">Nada pendiente de revisión. Buen trabajo.</p>
          : <div className="card-grid">
              {data.waiting_review.map((m) =>
                <MatterCard key={m.id} matter={m} onOpen={onOpen} />)}
            </div>}
      </section>

      <section className="panel">
        <h2>Actividad reciente</h2>
        <ul className="activity-list">
          {data.recent_activity.map((a) => (
            <li key={a.id}>
              <span className="muted">{new Date(a.occurred_at).toLocaleString('es-ES')}</span>
              <strong>{a.title}</strong>
              <span className="muted">{a.reference} · {a.matter_title}
                {a.user_name ? ` · ${a.user_name}` : ''}</span>
            </li>
          ))}
          {data.recent_activity.length === 0 && <li className="muted">Sin actividad aún.</li>}
        </ul>
      </section>
    </div>
  );
}
