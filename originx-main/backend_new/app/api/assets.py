from __future__ import annotations

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, File, Query, UploadFile
from fastapi.responses import FileResponse
from PIL import Image
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.dependencies import CurrentContext, get_current_context
from app.core.exceptions import OriginXError
from app.database.connection import get_db
from app.database.models import Asset
from app.services.audit_service import record_audit
from app.utils.file_validation import safe_resolve_storage_path, validate_upload
from app.utils.hashing import compute_phash, sha256_bytes

router = APIRouter(prefix="/assets", tags=["assets"])


def _serialize_asset(a: Asset) -> dict:
    return {
        "id": a.id,
        "org_id": a.org_id,
        "filename": a.filename,
        "content_type": a.content_type,
        "media_type": a.media_type,
        "size_bytes": a.size_bytes,
        "sha256": a.sha256,
        "phash": a.phash,
        "width": a.width,
        "height": a.height,
        "status": a.status,
        "published": a.published,
        "published_at": a.published_at.isoformat() if a.published_at else None,
        "created_at": a.created_at.isoformat(),
    }


@router.post("/upload")
async def upload_asset(
    file: UploadFile = File(...),
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    raw = await file.read()
    safe_name, media_type, content_type = validate_upload(
        file.filename or "upload.bin",
        file.content_type,
        len(raw),
        settings.max_upload_bytes,
    )

    asset_id = str(uuid.uuid4())
    storage_key = f"{ctx.org_id}/{asset_id}_{safe_name}"
    dest = safe_resolve_storage_path(settings.storage_path, storage_key)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(raw)

    digest = sha256_bytes(raw)
    phash = compute_phash(dest) if media_type == "image" else None
    width = None
    height = None
    if media_type == "image":
        try:
            with Image.open(dest) as img:
                width, height = img.size
        except Exception:
            pass

    asset = Asset(
        id=asset_id,
        org_id=ctx.org_id,
        uploaded_by=ctx.user.id,
        filename=safe_name,
        content_type=content_type,
        media_type=media_type,
        size_bytes=len(raw),
        sha256=digest,
        phash=phash,
        storage_key=storage_key,
        width=width,
        height=height,
        status="uploaded",
    )
    db.add(asset)
    record_audit(
        db,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="asset.upload",
        resource_type="asset",
        resource_id=asset.id,
        details={"filename": safe_name, "sha256": digest, "size_bytes": len(raw)},
    )
    db.commit()
    return {"data": _serialize_asset(asset)}


@router.get("")
def list_assets(
    q: Optional[str] = Query(default=None),
    media_type: Optional[str] = Query(default=None),
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    query = db.query(Asset).filter(Asset.org_id == ctx.org_id)
    if media_type:
        query = query.filter(Asset.media_type == media_type)
    if q:
        query = query.filter(Asset.filename.ilike(f"%{q}%"))
    items = query.order_by(Asset.created_at.desc()).all()
    return {"data": [_serialize_asset(a) for a in items], "total": len(items)}


@router.get("/{asset_id}")
def get_asset(
    asset_id: str,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    asset = db.query(Asset).filter(Asset.id == asset_id, Asset.org_id == ctx.org_id).first()
    if not asset:
        raise OriginXError(404, "asset_not_found", "Asset not found.")
    return {"data": _serialize_asset(asset)}


@router.get("/{asset_id}/download-url")
def get_download_url(
    asset_id: str,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    asset = db.query(Asset).filter(Asset.id == asset_id, Asset.org_id == ctx.org_id).first()
    if not asset:
        raise OriginXError(404, "asset_not_found", "Asset not found.")
    settings = get_settings()
    return {"data": {"url": f"{settings.api_v1_prefix}/assets/{asset.id}/content"}}


@router.get("/{asset_id}/content")
def get_asset_content(
    asset_id: str,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    asset = db.query(Asset).filter(Asset.id == asset_id, Asset.org_id == ctx.org_id).first()
    if not asset:
        raise OriginXError(404, "asset_not_found", "Asset not found.")
    settings = get_settings()
    path = safe_resolve_storage_path(settings.storage_path, asset.storage_key)
    if not path.exists():
        raise OriginXError(404, "file_missing", "Stored file not found.")
    return FileResponse(path, media_type=asset.content_type, filename=asset.filename)


@router.delete("/{asset_id}")
def delete_asset(
    asset_id: str,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    asset = db.query(Asset).filter(Asset.id == asset_id, Asset.org_id == ctx.org_id).first()
    if not asset:
        raise OriginXError(404, "asset_not_found", "Asset not found.")
    settings = get_settings()
    path = safe_resolve_storage_path(settings.storage_path, asset.storage_key)
    if path.exists():
        path.unlink(missing_ok=True)
    db.delete(asset)
    record_audit(
        db,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="asset.delete",
        resource_type="asset",
        resource_id=asset_id,
    )
    db.commit()
    return {"data": {"deleted": True, "id": asset_id}}
