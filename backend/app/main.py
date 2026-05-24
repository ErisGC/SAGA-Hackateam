"""SAGA — Entry point FastAPI.

Inicializa BD, carga el índice RAG, registra routers y sirve frontend estático.
"""
from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .api import actions as actions_api
from .api import audit as audit_api
from .api import chat as chat_api
from .api import users as users_api
from .api import whatsapp as whatsapp_api
from .geo_analyzer import api as geo_analyzer_api
from .config import settings
from .db import AsyncSessionLocal, init_db
from .brain.classifier import get_brain_provider
from .brand_intel import api as brand_intel_api
from .brand_intel.scheduler import start_scheduler, stop_scheduler
from .funnel import api as funnel_api
from .funnel.seed import already_seeded as fn_already_seeded
from .funnel.seed import seed_funnel
from .marketing import api as marketing_api
from .marketing.seed import already_seeded as mkt_already_seeded
from .marketing.seed import seed_marketing_data
from .messaging import api as messaging_api
from .messaging.senders import status as messaging_status
from .promotions import api as promotions_api
from .rag.retriever import retriever
from .seed import seed_audit_genesis, seed_demo_personas, seed_model_card

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")
log = logging.getLogger("saga")


@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("SAGA arrancando — inicializando BD")
    await init_db()
    log.info("Cargando índice RAG en memoria...")
    retriever.build()
    log.info(f"Índice RAG construido: {len(retriever.chunks)} chunks indexados.")
    async with AsyncSessionLocal() as session:
        await seed_demo_personas(session)
        await seed_model_card(session)
        await seed_audit_genesis(session)
        await session.commit()
    log.info("Personas demo + Model Card + Audit génesis sembrados.")
    # Seed marketing dataset (sólo si no existe ya)
    async with AsyncSessionLocal() as session:
        if not await mkt_already_seeded(session):
            log.info("Generando dataset sintético de marketing (1000 clientes)...")
            await seed_marketing_data(session, n_clientes=1000)
            await session.commit()
            log.info("Dataset de marketing sembrado.")
        else:
            log.info("Dataset de marketing ya presente — se omite seed.")
    # Seed funnel — sesiones, eventos, queries pre-login
    async with AsyncSessionLocal() as session:
        if not await fn_already_seeded(session):
            log.info("Generando dataset de funnel (500 sesiones pre-login)...")
            await seed_funnel(session, n_sesiones=500)
            await session.commit()
            log.info("Dataset de funnel sembrado.")
        else:
            log.info("Dataset de funnel ya presente — se omite seed.")
    log.info(f"LLM provider activo: {'Gemini' if settings.google_api_key else 'SAGA template fallback'}")
    # Inicializa el Brain (detecta automáticamente: modelo local LoRA → Gemini → reglas)
    brain = get_brain_provider()
    log.info(f"Brain provider activo: {brain.name}")
    # Pre-warm cache de las preguntas más comunes (background, no bloquea)
    if brain.name == "hf-lora":
        from .brain.prewarm import start_prewarm_task
        start_prewarm_task()
        log.info("Pre-warm de cache iniciado en background (15 preguntas frecuentes)")
    # Arranca el scheduler nocturno del Brand Intelligence
    start_scheduler()
    log.info("Brand Intelligence scheduler activo (corre cada noche 03:00)")
    yield
    stop_scheduler()
    log.info("SAGA apagado.")


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "SAGA — Sistema Asesor Generativo Aumentado.\n"
        "Plataforma de orquestación de conocimiento bancario para Banco Serfinanza S.A.\n"
        "Hack The Bank 2026 — Barranqui-IA."
    ),
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Rate limit muy simple (en memoria, suficiente para hackathon)
_rate_limit: dict[str, list[float]] = {}


@app.middleware("http")
async def simple_rate_limit(request: Request, call_next):
    if request.url.path.startswith("/api/"):
        ip = request.client.host if request.client else "unknown"
        now = time.time()
        window = 60.0
        bucket = _rate_limit.setdefault(ip, [])
        # purgar viejos
        _rate_limit[ip] = [t for t in bucket if now - t < window]
        if len(_rate_limit[ip]) >= settings.rate_limit_per_minute:
            return JSONResponse(
                status_code=429,
                content={"detail": f"Rate limit excedido ({settings.rate_limit_per_minute} req/min por IP)"},
            )
        _rate_limit[ip].append(now)
    return await call_next(request)


@app.middleware("http")
async def no_cache_for_html_and_js(request: Request, call_next):
    """Anti-caché para los archivos del frontend.

    El navegador a veces se queda con HTML/JS viejos del service worker o de su
    propio caché HTTP. Forzamos no-cache para garantizar que cada recarga trae
    la versión actual del servidor.
    """
    response = await call_next(request)
    path = request.url.path
    if (path == "/" or path.endswith(".html") or path.endswith(".js")
            or path in ("/cliente", "/asesor", "/admin", "/marketing",
                        "/brand-intel", "/landing", "/whatsapp-sim", "/reset")):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response


# Routers
app.include_router(chat_api.router)
app.include_router(actions_api.router)
app.include_router(audit_api.router)
app.include_router(users_api.router)
app.include_router(whatsapp_api.router)
app.include_router(marketing_api.router)
app.include_router(funnel_api.router)
app.include_router(messaging_api.router)
app.include_router(promotions_api.router)
app.include_router(brand_intel_api.router)
app.include_router(geo_analyzer_api.router)


@app.get("/api/v1/health")
async def health() -> dict:
    brain = get_brain_provider()
    return {
        "status": "ok",
        "version": settings.app_version,
        "rag_chunks": len(retriever.chunks),
        "llm_provider": "Gemini" if settings.google_api_key else "saga-template-v1",
        "brain_provider": brain.name,
        "messaging": messaging_status(),
        "modo_degradacion": 2 if not settings.google_api_key else 1,
    }


# Servir frontend
if settings.static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(settings.static_dir)), name="static")

# Servir PDFs generados (extractos, paz y salvo)
if settings.generated_dir.exists():
    app.mount("/files", StaticFiles(directory=str(settings.generated_dir)), name="files")


@app.get("/")
async def root() -> FileResponse:
    idx = settings.static_dir / "index.html"
    if idx.exists():
        return FileResponse(str(idx))
    return JSONResponse({"app": settings.app_name, "version": settings.app_version})


@app.get("/cliente")
async def cliente_page() -> FileResponse:
    """Vista del cliente — chat conversacional."""
    idx = settings.static_dir / "cliente.html"
    if idx.exists():
        return FileResponse(str(idx))
    return JSONResponse({"detail": "cliente.html no disponible"}, status_code=404)


@app.get("/reset")
async def reset_page() -> FileResponse:
    """Página de limpieza forzada — desregistra service worker, borra caché + localStorage."""
    idx = settings.static_dir / "reset.html"
    if idx.exists():
        return FileResponse(str(idx))
    return JSONResponse({"detail": "reset.html no disponible"}, status_code=404)


@app.get("/asesor")
async def asesor_page() -> FileResponse:
    idx = settings.static_dir / "asesor.html"
    if idx.exists():
        return FileResponse(str(idx))
    return JSONResponse({"detail": "asesor.html no disponible"}, status_code=404)


@app.get("/whatsapp-sim")
async def whatsapp_sim() -> FileResponse:
    idx = settings.static_dir / "whatsapp.html"
    if idx.exists():
        return FileResponse(str(idx))
    return JSONResponse({"detail": "whatsapp.html no disponible"}, status_code=404)


@app.get("/admin")
async def admin_page() -> FileResponse:
    idx = settings.static_dir / "admin.html"
    if idx.exists():
        return FileResponse(str(idx))
    return JSONResponse({"detail": "admin.html no disponible"}, status_code=404)


@app.get("/marketing")
async def marketing_page() -> FileResponse:
    idx = settings.static_dir / "marketing.html"
    if idx.exists():
        return FileResponse(str(idx))
    return JSONResponse({"detail": "marketing.html no disponible"}, status_code=404)


@app.get("/landing")
async def landing_page() -> FileResponse:
    idx = settings.static_dir / "landing.html"
    if idx.exists():
        return FileResponse(str(idx))
    return JSONResponse({"detail": "landing.html no disponible"}, status_code=404)


@app.get("/brand-intel")
async def brand_intel_page() -> FileResponse:
    idx = settings.static_dir / "brand_intel.html"
    if idx.exists():
        return FileResponse(str(idx))
    return JSONResponse({"detail": "brand_intel.html no disponible"}, status_code=404)


@app.get("/recomendador")
async def recomendador_page() -> FileResponse:
    idx = settings.static_dir / "recomendador.html"
    if idx.exists():
        return FileResponse(str(idx))
    return JSONResponse({"detail": "recomendador.html no disponible"}, status_code=404)


@app.get("/geo-analyzer")
async def geo_analyzer_page() -> FileResponse:
    idx = settings.static_dir / "geo_analyzer.html"
    if idx.exists():
        return FileResponse(str(idx))
    return JSONResponse({"detail": "geo_analyzer.html no disponible"}, status_code=404)


@app.get("/manifest.json")
async def manifest() -> FileResponse:
    m = settings.static_dir / "manifest.json"
    return FileResponse(str(m))


@app.get("/service-worker.js")
async def sw() -> FileResponse:
    m = settings.static_dir / "service-worker.js"
    return FileResponse(str(m), media_type="application/javascript")
