"""FastAPI entry point: `uvicorn app.main:app`."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .api import routes_auth, routes_catalog, routes_jobs, routes_videos
from .api.deps import AppContext
from .core.config import get_settings
from .core.security import RateLimiter
from .db.models import ModelRow
from .db.session import init_db, session_scope
from .providers.manager import ComfyUIProvider, WorkerManager
from .services.registry import ModelRegistry
from .services.runner import JobRunner

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("freeai")

MAX_JSON_BODY = 1_000_000  # bytes; uploads are checked separately in their endpoint


def _sync_models(registry: ModelRegistry) -> None:
    with session_scope() as db:
        for m in registry.all():
            row = db.get(ModelRow, m.id) or ModelRow(id=m.id)
            row.name, row.version, row.license = m.name, m.version, m.license
            row.capabilities = {"tasks": m.tasks, "min_gpu_memory_gb": m.min_gpu_memory_gb,
                                "max_clip_seconds": m.max_clip_seconds, "resolutions": m.resolutions}
            row.workflow_path = ",".join(sorted(m.workflows.values())) or None
            db.add(row)


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    init_db()
    registry = ModelRegistry.load(s.models_config, s.enabled_models)
    _sync_models(registry)
    manager = WorkerManager([ComfyUIProvider(s.workers_config)])
    runner = JobRunner(s, registry, manager)
    app.state.ctx = AppContext(
        settings=s, registry=registry, manager=manager, runner=runner,
        limiter=RateLimiter(s.rate_limit_per_minute), auth_limiter=RateLimiter(10),
    )
    await runner.start()
    if not s.enabled_models:
        log.warning("No models enabled. Set FREEAI_ENABLED_MODELS after reviewing licenses.")
    log.info("Free AI Video Studio backend started (%d workers configured)", len(manager.states))
    yield
    await runner.stop()


app = FastAPI(title="Free AI Video Studio API", version=routes_catalog.VERSION, lifespan=lifespan)

_s = get_settings()
if _s.cors_origins:  # a native app does not need CORS; only enable for listed web origins
    app.add_middleware(CORSMiddleware, allow_origins=_s.cors_origins, allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def guards(request: Request, call_next):
    ctx: AppContext | None = getattr(request.app.state, "ctx", None)
    if ctx is not None:
        ip = request.client.host if request.client else "unknown"
        if not ctx.limiter.allow(f"ip:{ip}"):
            return JSONResponse({"detail": "Rate limit exceeded"}, status_code=429, headers={"Retry-After": "30"})
    is_upload = request.url.path.endswith("/uploads/image")
    length = request.headers.get("content-length")
    if not is_upload and length and length.isdigit() and int(length) > MAX_JSON_BODY:
        return JSONResponse({"detail": "Request body too large"}, status_code=413)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = response.headers.get("Cache-Control", "no-store")
    return response


for r in (routes_auth.router, routes_jobs.router, routes_catalog.router, routes_videos.router):
    app.include_router(r, prefix="/api/v1")
