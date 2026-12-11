# LawLab — asistente local para despachos laboralistas

LawLab ayuda a pequeños despachos de derecho laboral español con la primera
instancia tediosa: triaje de expedientes, extracción de datos de documentos,
cálculo verificable de indemnizaciones y borradores listos para revisar.
Todo en local (Ollama), sin enviar datos de clientes fuera del equipo.
No sustituye al abogado: una persona confirma datos, estrategia y firma.

Cliente objetivo: Bores y Cía (Sevilla).

## Estado: fase 1 v2 — núcleo del despacho

Despacho con usuarios y roles, tablero kanban de expedientes, cronología,
documentos versionados, clientes y cálculo de despido con confirmación,
con datos ficticios de demostración. Arquitectura y fases en
[`docs/ARQUITECTURA-V2.md`](docs/ARQUITECTURA-V2.md); alfa anterior en
[`docs/ALFA.md`](docs/ALFA.md). Entrada demo: `abogado@demo.lawlab` /
`demo1234` (también equipo@, admin@ y cliente@demo.lawlab).

```bash
./run_lawlab.sh        # backend 127.0.0.1:8000 + web 127.0.0.1:5173
```

## Piezas

- `backend-api/` — FastAPI + SQLite (expedientes) + Ollama local.
  Calculadora única en `services/calculator.py`; pipeline en dos pasos
  (extraer no calcula; confirmar calcula) en `api/v1/routers/pipeline.py`.
  RAG de legislación con ChromaDB opcional (`requirements-rag.txt`).
- `frontend-web/` — React + TypeScript + Vite (PWA local). El antiguo
  frontend Swift se eliminó el 11 dic 2026.
- `docs/` — lógica de negocio, sesiones y guía de la alfa.
- `scripts/alfa.sh` — arranque en un comando.

## Tests

```bash
cd backend-api && .venv/bin/pytest -q
cd frontend-web && npm run build
```

## Límites actuales

Solo local, sin autenticación ni roles, sin motor de plazos y con una materia
completa (despido). Sin datos reales de clientes hasta cerrar autenticación.
Ver `docs/ALFA.md`.
