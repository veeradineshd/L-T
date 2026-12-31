import uuid
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from app.api import (analysis, assets, auth, consent, evidence, health, integrations, policies, provenance,
                     reviews, rights, uploads, users)
from app.core.config import get_settings
from app.core.exceptions import error_response, install_handlers
from app.core.logging import configure_logging
from app.core.security import RateLimiter
from app.database.connection import get_engine
from app.database.models import Base


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    settings.validate_production()
    if settings.database_url.startswith("sqlite"):  # development only; Postgres uses migrations
        Base.metadata.create_all(get_engine())
    yield


def create_app() -> FastAPI:
    configure_logging()
    settings = get_settings()
    app = FastAPI(title="ORIGINX API", version="1.0.0", lifespan=lifespan,
                  description="Pre-publication content compliance gate. Findings are indicators, not proof.")
    limiter = RateLimiter()

    @app.middleware("http")
    async def guard(request: Request, call_next):
        request.state.request_id = str(uuid.uuid4())
        client = request.client.host if request.client else "unknown"
        limit = 10 if request.url.path.startswith("/api/v1/auth/") and request.method == "POST" \
            else settings.rate_limit_per_minute
        if request.method != "OPTIONS" and not limiter.allow(f"{client}:{limit}", limit):
            return error_response(request, 429, "rate_limited", "Too many requests")
        length = request.headers.get("content-length", "0")
        if length.isdigit() and int(length) > (settings.max_upload_mb + 2) * 1_000_000:
            return error_response(request, 413, "file_too_large", "Request body is too large")
        response = await call_next(request)
        response.headers.update({"X-Request-ID": request.state.request_id, "X-Content-Type-Options": "nosniff",
                                 "Cache-Control": "no-store"})
        return response

    app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
                       allow_methods=["*"], allow_headers=["Authorization", "Content-Type", "X-Organisation-Id",
                                                           "Idempotency-Key"],
                       expose_headers=["X-Request-ID", "Content-Disposition"])
    install_handlers(app)
    for module in (health, auth, users, uploads, assets, analysis, provenance, rights, consent, policies,
                   evidence, reviews, integrations):
        app.include_router(module.router, prefix="/api/v1")
    return app


app = create_app()
