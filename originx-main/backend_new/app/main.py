from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import (
    analysis,
    assets,
    auth,
    consent,
    evidence,
    health,
    policies,
    provenance,
    reviews,
    rights,
    users,
)
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import setup_logging
from app.database.connection import init_db


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    setup_logging(settings.debug)
    settings.storage_path.mkdir(parents=True, exist_ok=True)
    init_db()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="OriginX / Provenance-Graph: AI Content Compliance as a Pre-Publication Gate",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)

    prefix = settings.api_v1_prefix
    app.include_router(health.router, prefix=prefix)
    app.include_router(auth.router, prefix=prefix)
    app.include_router(assets.router, prefix=prefix)
    app.include_router(analysis.router, prefix=prefix)
    app.include_router(rights.router, prefix=prefix)
    app.include_router(consent.router, prefix=prefix)
    app.include_router(policies.router, prefix=prefix)
    app.include_router(provenance.router, prefix=prefix)
    app.include_router(evidence.router, prefix=prefix)
    app.include_router(reviews.router, prefix=prefix)
    app.include_router(users.router, prefix=prefix)

    return app


app = create_app()
