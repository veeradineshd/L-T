from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.connection import get_db

router = APIRouter(tags=["health"])


@router.get("/health")
def health():
    s = get_settings()
    return {
        "data": {
            "status": "ok",
            "service": s.app_name,
            "version": s.app_version,
            "environment": s.environment,
        }
    }


@router.get("/health/ready")
def health_ready(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {
        "data": {
            "status": "ready",
            "database": "connected",
        }
    }
