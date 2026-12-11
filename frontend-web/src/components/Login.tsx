import { useState } from 'react';
import { api, setToken } from '../api';
import type { User } from '../types';

export default function Login({ onLogin }: { onLogin: (u: User) => void }) {
  const [email, setEmail] = useState('abogado@demo.lawlab');
  const [password, setPassword] = useState('demo1234');
  const [error, setError] = useState('');

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    try {
      const { token, user } = await api.login(email, password);
      setToken(token);
      onLogin(user);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'No se pudo entrar.');
    }
  };

  return (
    <main className="login-wrap">
      <section className="login-card">
        <div className="brand-mark">⚖️</div>
        <h1>LawLab</h1>
        <p className="muted">El despacho laboralista, ordenado. Fase 1 · núcleo del despacho.</p>
        <form onSubmit={submit}>
          <label>Correo
            <input value={email} onChange={(e) => setEmail(e.target.value)} required />
          </label>
          <label>Contraseña
            <input type="password" value={password}
              onChange={(e) => setPassword(e.target.value)} required />
          </label>
          {error && <p className="error">{error}</p>}
          <button className="primary big" type="submit">Entrar al despacho</button>
        </form>
        <p className="muted small">
          Demo ficticia: abogado@ / equipo@ / admin@ / cliente@demo.lawlab · demo1234
        </p>
      </section>
    </main>
  );
}
