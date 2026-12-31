import uuid
from fastapi import APIRouter, Depends, Response
from app.core.config import get_settings
from app.core.dependencies import Context, Paging, context, require
from app.database.models import Asset, now
from app.schemas.asset import AssetOut, Envelope
from app.services import asset_service
from app.services.notification_service import record
from app.services.storage_service import storage

router = APIRouter(prefix="/assets", tags=["assets"])


@router.get("", response_model=Envelope[list[AssetOut]])
def list_assets(kind: str | None = None, q: str | None = None, paging: Paging = Depends(),
                ctx: Context = Depends(context)):
    where = [Asset.deleted_at.is_(None)]
    if kind:
        where.append(Asset.kind == kind)
    if q:
        where.append(Asset.filename.icontains(q, autoescape=True))
    items, meta = ctx.repo.page(Asset, *where, page=paging.page, page_size=paging.page_size)
    return {"data": items, "meta": meta}


@router.get("/{asset_id}", response_model=Envelope[AssetOut])
def get(asset_id: uuid.UUID, ctx: Context = Depends(context)):
    return {"data": asset_service.get_asset(ctx, asset_id)}


@router.get("/{asset_id}/download-url")
def download_url(asset_id: uuid.UUID, ctx: Context = Depends(context)):
    asset = asset_service.get_asset(ctx, asset_id)
    url = storage().signed_url(get_settings().media_bucket, asset.storage_path)
    return {"success": True, "data": {"url": url, "expires_in": get_settings().signed_url_seconds if url else None,
                                      "fallback": f"/api/v1/assets/{asset.id}/content"}}


@router.get("/{asset_id}/content")
def content(asset_id: uuid.UUID, ctx: Context = Depends(context)):
    asset = asset_service.get_asset(ctx, asset_id)
    data = storage().get(get_settings().media_bucket, asset.storage_path)
    return Response(data, media_type=asset.mime,
                    headers={"Content-Disposition": f'attachment; filename="{asset.filename}"'})


@router.delete("/{asset_id}")
def delete(asset_id: uuid.UUID, ctx: Context = Depends(require("analyst"))):
    """Soft delete: the original and its evidence are preserved."""
    asset = asset_service.get_asset(ctx, asset_id)
    asset.deleted_at = now()
    record(ctx.repo, ctx.user_id, "asset.deleted", "asset", asset.id)
    return {"success": True, "data": {"deleted": True}}
