import shutil
from fastapi import APIRouter
from sqlalchemy import text
from app.core.config import get_settings
from app.database.connection import get_engine

router = APIRouter(prefix="/health", tags=["health"])


@router.get("")
def health():
    return {"success": True, "data": {"status": "ok"}}


@router.get("/ready")
def ready():
    s = get_settings()
    try:
        with get_engine().connect() as c:
            c.execute(text("select 1"))
        database = True
    except Exception:
        database = False
    return {"success": True, "data": {
        "database": database, "opa": bool(s.opa_url or shutil.which(s.opa_binary)),
        "exiftool": bool(shutil.which(s.exiftool_path)),
        "ai_detector": "configured" if s.generator_model_path else "demo" if s.demo_mode else "unavailable"}}
