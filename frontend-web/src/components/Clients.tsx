import { useState } from 'react';
import type { Party } from '../types';

export default function Clients({ parties, canWrite, onCreate }: {
  parties: Party[]; canWrite: boolean;
  onCreate: (data: Record<string, unknown>) => Promise<void>;
}) {
  const [name, setName] = useState('');
  const [kind, setKind] = useState('cliente');
  const groups: [string, Party[]][] = [
    ['Clientes', parties.filter((p) => p.kind === 'cliente')],
    ['Partes contrarias', parties.filter((p) => p.kind === 'contraria')],
  ];
  return (
    <div className="stack">
      {groups.map(([label, list]) => (
        <section key={label} className="panel">
          <h2>{label} ({list.length})</h2>
          <div className="card-grid">
            {list.map((p) => (
              <article key={p.id} className="party-card">
                <strong>{p.kind === 'cliente' ? '🧑' : '🏢'} {p.name}</strong>
                <span className="muted">{p.email || 'Sin correo'} · {p.matter_count ?? 0} expedientes</span>
                {p.notes && <span className="muted">{p.notes}</span>}
              </article>
            ))}
          </div>
        </section>
      ))}
      {canWrite && (
        <form className="panel form" onSubmit={async (e) => {
          e.preventDefault(); await onCreate({ kind, name }); setName('');
        }}>
          <h3>Nueva parte</h3>
          <select value={kind} onChange={(e) => setKind(e.target.value)}>
            <option value="cliente">Cliente</option>
            <option value="contraria">Parte contraria</option>
          </select>
          <input placeholder="Nombre" value={name}
            onChange={(e) => setName(e.target.value)} required />
          <button className="primary" type="submit">Añadir</button>
        </form>
      )}
    </div>
  );
}
