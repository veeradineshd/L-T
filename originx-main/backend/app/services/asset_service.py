import os
import tempfile
import uuid
from app.core.config import get_settings
from app.core.exceptions import NotFound
from app.database.models import Asset
from app.services.notification_service import record
from app.services.storage_service import storage
from app.utils.file_validation import validate
from app.utils.hashing import sha256_bytes
from app.utils.media_processing import extract_metadata


def temp_file(data: bytes, filename: str) -> str:
    fd, path = tempfile.mkstemp(suffix=os.path.splitext(filename)[1].lower())
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    return path


def ingest(ctx, filename: str, declared_mime: str | None, data: bytes, parent_id=None) -> Asset:
    s = get_settings()
    name, mime, kind = validate(filename, declared_mime, data, s.max_upload_mb * 1_000_000)
    if parent_id:
        get_asset(ctx, parent_id)
    path = temp_file(data, name)
    try:
        meta = extract_metadata(path, kind)
    finally:
        os.unlink(path)
    asset_id = uuid.uuid4()
    key = storage().put(s.media_bucket, f"{ctx.org_id}/{asset_id}/{name}", data, mime)
    asset = ctx.repo.add(Asset, id=asset_id, uploaded_by=ctx.user_id, filename=name, storage_path=key, mime=mime,
                         kind=kind, size=len(data), sha256=sha256_bytes(data), meta=meta, parent_asset_id=parent_id)
    record(ctx.repo, ctx.user_id, "asset.uploaded", "asset", asset.id, {"sha256": asset.sha256})
    return asset


def get_asset(ctx, asset_id) -> Asset:
    asset = ctx.repo.get(Asset, asset_id)
    if asset.deleted_at:
        raise NotFound("Asset not found")
    return asset


def verify_integrity(asset: Asset) -> bool:
    return sha256_bytes(storage().get(get_settings().media_bucket, asset.storage_path)) == asset.sha256
