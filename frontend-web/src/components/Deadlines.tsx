import { useState } from 'react';
import {
  DEADLINE_STATE, SEMAPHORE, fmtDate,
  type Deadline, type Review, type Task, type User,
} from '../types';

export function DeadlineCard({ deadline, onOpen }: {
  deadline: Deadline; onOpen?: (id: string) => void;
}) {
  const sem = SEMAPHORE[deadline.semaphore.level];
  const remaining = deadline.semaphore.business_days_remaining;
  return (
    <article className="deadline-card" style={{ borderLeftColor: sem.color }}>
      <div className="deadline-main">
        <span className="dot big-dot" style={{ background: sem.color }} />
        <div>
          <strong>{fmtDate(deadline.demanda_deadline)}</strong>
          <span className="chip" style={{ background: sem.color }}>{sem.label}</span>
          <p className="muted small">
            {deadline.state === 'suspendido'
              ? `Quedan ${remaining} días hábiles al reanudarse`
              : remaining < 0
                ? `Venció hace ${Math.abs(remaining)} días hábiles`
                : `Quedan ${remaining} días hábiles`}
            {' · '}{DEADLINE_STATE[deadline.state] ?? deadline.state}
          </p>
          <p className="small">
            {onOpen
              ? <button className="linklike" onClick={() => onOpen(deadline.matter_id)}>
                  {deadline.reference} · {deadline.matter_title}
                </button>
              : <>{deadline.reference} · {deadline.matter_title}</>}
          </p>
          <p className="muted small">
            Efectos {fmtDate(deadline.effects_date)}
            {deadline.papeleta_date && <> · Papeleta {fmtDate(deadline.papeleta_date)}</>}
            {deadline.conciliation_date && <> · Acto {fmtDate(deadline.conciliation_date)}</>}
            {!deadline.papeleta_date &&
              <> · Papeleta hasta {fmtDate(deadline.papeleta_deadline)}</>}
            {deadline.result.resume_date && deadline.state !== 'sin_papeleta' &&
              <> · Reanuda {fmtDate(deadline.result.resume_date)}</>}
          </p>
        </div>
      </div>
    </article>
  );
}

export function DeadlineCalendar({ deadlines, onOpen }: {
  deadlines: Deadline[]; onOpen: (id: string) => void;
}) {
  const byMonth = new Map<string, Deadline[]>();
  for (const d of deadlines) {
    const key = d.demanda_deadline.slice(0, 7);
    byMonth.set(key, [...(byMonth.get(key) ?? []), d]);
  }
  if (deadlines.length === 0) {
    return <p className="muted">Sin plazos calculados. Entra en un expediente
      de despido, pestaña «Plazos y tareas», y confirma la fecha de efectos.</p>;
  }
  return (
    <div className="stack">
      {[...byMonth.entries()].map(([month, items]) => (
        <section key={month} className="panel stack">
          <h2>{new Date(`${month}-15T12:00:00`).toLocaleDateString('es-ES',
            { month: 'long', year: 'numeric' })}</h2>
          {items.map((d) => <DeadlineCard key={d.id} deadline={d} onOpen={onOpen} />)}
        </section>
      ))}
      <p className="muted small">
        Motor determinista (ET art. 59.3, LRJS arts. 103.1 y 65.1): 20 días
        hábiles, suspensión por papeleta. Festivos semilla Sevilla/Andalucía,
        confirmar cada año. Pendiente de validación por Rafael antes de usar
        con casos reales; la IA no calcula plazos.
      </p>
    </div>
  );
}

export function TaskList({ tasks, onToggle, onOpen, showMatter = true }: {
  tasks: Task[];
  onToggle?: (task: Task) => void;
  onOpen?: (id: string) => void;
  showMatter?: boolean;
}) {
  if (tasks.length === 0) return <p className="muted">Sin tareas pendientes. 🎉</p>;
  return (
    <ul className="task-list">
      {tasks.map((t) => (
        <li key={t.id} className={t.status === 'hecha' ? 'task done' : 'task'}>
          <label className="check">
            <input type="checkbox" checked={t.status === 'hecha'}
              disabled={!onToggle} onChange={() => onToggle?.(t)} />
            <span>{t.title}</span>
          </label>
          <span className="muted small">
            {t.assignee_name ?? t.assignee_role}
            {t.due_date && <> · vence {fmtDate(t.due_date)}</>}
            {showMatter && onOpen && <> ·{' '}
              <button className="linklike" onClick={() => onOpen(t.matter_id)}>
                {t.reference}
              </button></>}
          </span>
        </li>
      ))}
    </ul>
  );
}

export function ReviewQueue({ reviews, user, onDecide, onOpen }: {
  reviews: Review[]; user: User;
  onDecide: (review: Review, decision: string, note: string) => void;
  onOpen: (id: string) => void;
}) {
  const [notes, setNotes] = useState<Record<string, string>>({});
  if (reviews.length === 0) {
    return <p className="muted">Nada esperando revisión del abogado. Buen trabajo.</p>;
  }
  return (
    <div className="stack">
      {reviews.map((r) => (
        <article key={r.id} className="review-card">
          <button className="linklike" onClick={() => onOpen(r.matter_id)}>
            {r.reference} · {r.matter_title}
          </button>
          <p className="muted small">
            Preparado por {r.requested_by_name ?? 'equipo'}
            {r.note && <> · «{r.note}»</>}
          </p>
          {user.role === 'abogado' && (
            <div className="review-actions">
              <input placeholder="Nota (obligatoria si devuelves)"
                value={notes[r.id] ?? ''}
                onChange={(e) => setNotes({ ...notes, [r.id]: e.target.value })} />
              <button className="primary"
                onClick={() => onDecide(r, 'aprobada', notes[r.id] ?? '')}>
                ✅ Aprobar
              </button>
              <button onClick={() => onDecide(r, 'devuelta', notes[r.id] ?? '')}>
                ↩️ Devolver
              </button>
            </div>
          )}
        </article>
      ))}
    </div>
  );
}
