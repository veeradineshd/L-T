import uuid
from fastapi import APIRouter, Depends, File, Form, UploadFile
from app.api.uploads import read_limited
from app.core.dependencies import Context, Paging, context, require
from app.database.models import RightsAsset
from app.schemas.asset import Envelope
from app.schemas.rights import Licence, RightsOut, RightsUpdate
from app.services import rights_service
from app.services.notification_service import record

router = APIRouter(prefix="/rights", tags=["rights"])
editor = require("analyst")


@router.post("", status_code=201, response_model=Envelope[RightsOut])
def create(title: str = Form(..., min_length=1), owner: str = Form(..., min_length=1),
           licence_status: Licence = Form("all_rights_reserved"), file: UploadFile | None = File(None),
           ctx: Context = Depends(editor)):
    upload = (file.filename or "file", file.content_type, read_limited(file)) if file else None
    item = rights_service.create(ctx, title, owner, licence_status, upload)
    record(ctx.repo, ctx.user_id, "rights.created", "rights", item.id)
    return {"data": item}


@router.get("", response_model=Envelope[list[RightsOut]])
def list_rights(q: str | None = None, paging: Paging = Depends(), ctx: Context = Depends(context)):
    where = [RightsAsset.active.is_(True)] + ([RightsAsset.title.icontains(q, autoescape=True)] if q else [])
    items, meta = ctx.repo.page(RightsAsset, *where, page=paging.page, page_size=paging.page_size)
    return {"data": items, "meta": meta}


@router.get("/{right_id}", response_model=Envelope[RightsOut])
def get(right_id: uuid.UUID, ctx: Context = Depends(context)):
    return {"data": ctx.repo.get(RightsAsset, right_id)}


@router.put("/{right_id}", response_model=Envelope[RightsOut])
def update(right_id: uuid.UUID, body: RightsUpdate, ctx: Context = Depends(editor)):
    item = ctx.repo.get(RightsAsset, right_id)
    for key, value in body.model_dump().items():
        setattr(item, key, value)
    record(ctx.repo, ctx.user_id, "rights.updated", "rights", item.id)
    return {"data": item}


@router.delete("/{right_id}")
def delete(right_id: uuid.UUID, ctx: Context = Depends(editor)):
    item = ctx.repo.get(RightsAsset, right_id)
    item.active = False
    record(ctx.repo, ctx.user_id, "rights.deactivated", "rights", item.id)
    return {"success": True, "data": {"deleted": True}}
