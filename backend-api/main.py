import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.v1.routers import analysis, cases, chat, documents, drafting, pipeline, system
from firm.router import router as firm_router

# Setup Logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")

app = FastAPI(
    title="LawLab API - Asistente de Derecho Laboral Español",
    description="Backend de IA local especializado en redactar demandas, calcular plazos y analizar viabilidad legal.",
    version="0.5.0-fase5"
)

# CORS Configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register API Routers
app.include_router(system.router, prefix="/api/v1", tags=["System"])
app.include_router(chat.router, prefix="/api/v1/chat", tags=["Chat"])
app.include_router(documents.router, prefix="/api/v1", tags=["Documents"])
app.include_router(analysis.router, prefix="/api/v1/analysis", tags=["Analysis"])
app.include_router(drafting.router, prefix="/api/v1/drafting", tags=["Drafting"])
app.include_router(pipeline.router, prefix="/api/v1/pipeline", tags=["Pipeline"])
app.include_router(cases.router, prefix="/api/v1/cases", tags=["Cases"])
# Núcleo del despacho v2 (fase 1): auth, roles, expedientes, tablero.
app.include_router(firm_router, prefix="/api/v2")

@asynccontextmanager
async def lifespan(_app):
    # Pre-warm solo si las dependencias RAG están instaladas; el backend
    # debe arrancar sin ellas (expedientes y calculadora no las necesitan).
    try:
        import asyncio
        from services.rag_service import get_embeddings
        logging.info("Pre-warming embeddings model...")
        await asyncio.to_thread(get_embeddings)
        logging.info("Embeddings model loaded and cached.")
    except Exception as e:
        logging.warning(f"Embeddings no disponibles, RAG desactivado: {e}")
    yield


app.router.lifespan_context = lifespan


@app.get("/health")
def health():
    return {"status": "ok", "service": "lawlab"}


@app.get("/ready")
def ready():
    """Listo solo si las bases locales responden (sin exponer rutas)."""
    from fastapi.responses import JSONResponse
    checks = {}
    try:
        from firm import store as _store
        conn = _store.connect()
        conn.execute("SELECT COUNT(*) FROM firms").fetchone()
        conn.close()
        checks["firm_db"] = True
    except Exception:
        checks["firm_db"] = False
    try:
        from firm import knowledge as _knowledge
        conn = _knowledge.connect()
        conn.execute("SELECT COUNT(*) FROM knowledge_articles").fetchone()
        conn.close()
        checks["knowledge_db"] = True
    except Exception:
        checks["knowledge_db"] = False
    ok = all(checks.values())
    return JSONResponse({"ready": ok, "checks": checks},
                        status_code=200 if ok else 503)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=False)  # alfa: solo local, sin autenticación todavía
