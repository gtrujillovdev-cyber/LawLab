import { STATUSES, type Dashboard as Dash, type Review, type Task, type User } from '../types';
import { MatterCard } from './Board';
import { DeadlineCard, ReviewQueue, TaskList } from './Deadlines';

export default function Dashboard({ data, user, onOpen, onToggleTask, onDecideReview }: {
  data: Dash; user: User; onOpen: (id: string) => void;
  onToggleTask: (task: Task) => void;
  onDecideReview: (review: Review, decision: string, note: string) => void;
}) {
  return (
    <div className="stack">
      {(data.unread_count ?? 0) > 0 && (
        <section className="panel stack">
          <h2>💬 Mensajes sin leer ({data.unread_count})</h2>
          {(data.unread_messages ?? []).slice(0, 5).map((m) => (
            <button key={m.id} className="matter-card" onClick={() => m.matter_id && onOpen(m.matter_id)}>
              <strong>{m.reference} · {m.sender_name}</strong>
              <span className="muted small">{m.body}</span>
            </button>
          ))}
        </section>
      )}
      <section className="semaphores" aria-label="Semáforo del despacho">
        {STATUSES.map((s) => (
          <div key={s.id} className="semaphore">
            <span className="dot big-dot" style={{ background: s.color }} />
            <strong>{data.by_status[s.id] ?? 0}</strong>
            <span>{s.label}</span>
          </div>
        ))}
      </section>

      <section className="panel stack">
        <h2>🚦 Vencimientos próximos ({data.upcoming_deadlines.length})</h2>
        {data.upcoming_deadlines.length === 0
          ? <p className="muted">Sin plazos calculados todavía.</p>
          : data.upcoming_deadlines.map((d) =>
              <DeadlineCard key={d.id} deadline={d} onOpen={onOpen} />)}
        <p className="muted small">{data.holidays_note} Plazos pendientes de
          validación por Rafael.</p>
      </section>

      <div className="two-col">
        <section className="panel stack">
          <h2>⏳ Cola de revisión del abogado ({data.review_queue.length})</h2>
          <ReviewQueue reviews={data.review_queue} user={user}
            onDecide={onDecideReview} onOpen={onOpen} />
          {data.waiting_review.length > data.review_queue.length && (
            <div className="card-grid">
              {data.waiting_review.map((m) =>
                <MatterCard key={m.id} matter={m} onOpen={onOpen} />)}
            </div>)}
        </section>
        <section className="panel stack">
          <h2>✅ Mis tareas pendientes ({data.my_pending_tasks.length})</h2>
          <TaskList tasks={data.my_pending_tasks} onToggle={onToggleTask}
            onOpen={onOpen} />
        </section>
      </div>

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
