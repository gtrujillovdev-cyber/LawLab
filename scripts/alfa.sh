#!/bin/bash
# LawLab fase 1 (núcleo del despacho) — arranque local en un comando.
#
# Levanta el backend FastAPI en 127.0.0.1:8000 y la web Vite en
# 127.0.0.1:5173, y los apaga a los dos con Ctrl+C. Sin Docker: la alfa
# no necesita ChromaDB para expedientes, calculadora y borrador; el RAG
# de legislación es opcional y la web lo muestra como apagado si no está.
#
# Solo local y sin autenticación: no exponer a la red ni usar con datos
# reales de clientes todavía (ver docs/ALFA.md).
set -euo pipefail

BASE_DIR="$(cd "$(dirname "$0")/.." && pwd)"
BACKEND_DIR="$BASE_DIR/backend-api"
FRONTEND_DIR="$BASE_DIR/frontend-web"

# Node/npm en el m4 vienen de Homebrew y no están en el PATH de SSH.
export PATH="/opt/homebrew/bin:$PATH"

if [ ! -x "$BACKEND_DIR/.venv/bin/uvicorn" ]; then
    echo "Falta el entorno del backend. Créalo una vez con:" >&2
    echo "  cd backend-api && python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt" >&2
    exit 1
fi
if [ ! -d "$FRONTEND_DIR/node_modules" ]; then
    echo "Faltan las dependencias de la web. Instálalas una vez con:" >&2
    echo "  cd frontend-web && npm install" >&2
    exit 1
fi
for port in 8000 5173; do
    if lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1; then
        echo "El puerto $port ya está ocupado. Cierra lo que lo usa y reintenta." >&2
        exit 1
    fi
done

if curl -s --max-time 2 http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
    echo "Ollama activo en http://127.0.0.1:11434"
else
    echo "Aviso: Ollama no responde. La web arranca igual; extracción y borrador" >&2
    echo "necesitan Ollama (arráncalo con 'ollama serve' en otra terminal)." >&2
fi

cleanup() {
    echo
    echo "Apagando LawLab…"
    kill "${BACKEND_PID:-}" "${FRONTEND_PID:-}" 2>/dev/null || true
    wait "${BACKEND_PID:-}" "${FRONTEND_PID:-}" 2>/dev/null || true
}
trap cleanup INT TERM EXIT

echo "Backend:  http://127.0.0.1:8000  (API: /docs)"
WEB_HOST="${LAWLAB_WEB_HOST:-127.0.0.1}"
echo "Web alfa: http://$WEB_HOST:5173"
echo "Ctrl+C apaga los dos."
echo

cd "$BACKEND_DIR"
# Seed demo ficticio idempotente (usuarios demo, ver docs/SESIONES.md).
.venv/bin/python -m firm.seed
.venv/bin/uvicorn main:app --host 127.0.0.1 --port 8000 &
BACKEND_PID=$!

cd "$FRONTEND_DIR"
npm run dev -- --host "$WEB_HOST" --port 5173 &
FRONTEND_PID=$!

wait "$BACKEND_PID" "$FRONTEND_PID"
