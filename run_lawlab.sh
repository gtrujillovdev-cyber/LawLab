#!/bin/bash
# LawLab — arranque local del backend (FastAPI + ChromaDB + Ollama).
# El frontend es una app web (React + TypeScript + Vite) en frontend-web/;
# el antiguo frontend Swift fue eliminado el 11 dic 2026.
set -euo pipefail

BASE_DIR="$(cd "$(dirname "$0")" && pwd)"
BACKEND_DIR="$BASE_DIR/backend-api"

if ! docker info >/dev/null 2>&1; then
    echo "Docker no responde. Ábrelo y vuelve a ejecutar este script." >&2
    exit 1
fi

echo "Levantando ChromaDB y FastAPI…"
cd "$BACKEND_DIR" && docker compose up -d

if curl -s http://localhost:11434/api/tags >/dev/null 2>&1; then
    echo "Ollama activo en http://localhost:11434"
else
    echo "Ollama no responde: arráncalo con 'ollama serve' en otra terminal." >&2
fi

echo "Backend: http://localhost:8000/docs"
echo "Frontend web: cd frontend-web && npm run dev (cuando exista)"
