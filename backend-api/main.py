import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from firm.router import router as firm_router

# Setup Logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")

app = FastAPI(
    title="LawLab API - Asistente de Derecho Laboral Español",
    description="Núcleo del despacho (v2): expedientes, plazos, triaje, portal e IA citada con revisión humana.",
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

# Solo API v2 con autenticación y roles. La API v1 de la alfa (sin auth)
# se eliminó el 11 dic 2026: el frontend no la usaba.
app.include_router(firm_router, prefix="/api/v2")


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
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=False)  # solo local; exponer vía Tailscale/VPN, nunca a internet
