import { STATUSES, statusColor, type Matter } from '../types';

export function MatterCard({ matter, onOpen }: {
  matter: Matter; onOpen: (id: string) => void;
}) {
  return (
    <button className="matter-card" onClick={() => onOpen(matter.id)}>
      <span className="ref">{matter.reference}</span>
      <strong>{matter.title}</strong>
      <span className="muted">{matter.client_name ?? 'Sin cliente'}
        {matter.opposing_name ? ` · vs ${matter.opposing_name}` : ''}</span>
      <span className="card-meta">
        <span className="chip" style={{ background: statusColor(matter.status) }}>
          {matter.matter_type}
        </span>
        <span>📄 {matter.document_count}</span>
        <span>🕘 {matter.activity_count}</span>
        <span className="muted">{matter.responsible_name ?? ''}</span>
      </span>
    </button>
  );
}

export default function Board({ matters, onOpen }: {
  matters: Matter[]; onOpen: (id: string) => void;
}) {
  return (
    <div className="board" aria-label="Tablero de expedientes">
      {STATUSES.map((status) => {
        const column = matters.filter((m) => m.status === status.id);
        return (
          <section key={status.id} className="board-col">
            <header>
              <span className="dot" style={{ background: status.color }} />
              {status.label}
              <span className="count">{column.length}</span>
            </header>
            {column.map((m) => <MatterCard key={m.id} matter={m} onOpen={onOpen} />)}
            {column.length === 0 && <p className="muted small empty">Sin expedientes</p>}
          </section>
        );
      })}
    </div>
  );
}
