import uuid
from fastapi import APIRouter, Depends
from app.core.dependencies import Context, Paging, context, require
from app.database.models import Consent, now
from app.schemas.asset import Envelope
from app.schemas.consent import ConsentIn, ConsentOut
from app.services import consent_service
from app.services.notification_service import record

router = APIRouter(prefix="/consent", tags=["consent"])
editor = require("analyst")


@router.post("", status_code=201, response_model=Envelope[ConsentOut])
def create(body: ConsentIn, ctx: Context = Depends(editor)):
    item = ctx.repo.add(Consent, **body.model_dump())
    record(ctx.repo, ctx.user_id, "consent.created", "consent", item.id)
    return {"data": consent_service.view(item)}


@router.get("", response_model=Envelope[list[ConsentOut]])
def list_consent(paging: Paging = Depends(), ctx: Context = Depends(context)):
    items, meta = ctx.repo.page(Consent, page=paging.page, page_size=paging.page_size)
    return {"data": [consent_service.view(c) for c in items], "meta": meta}


@router.get("/{consent_id}", response_model=Envelope[ConsentOut])
def get(consent_id: uuid.UUID, ctx: Context = Depends(context)):
    return {"data": consent_service.view(ctx.repo.get(Consent, consent_id))}


@router.put("/{consent_id}", response_model=Envelope[ConsentOut])
def update(consent_id: uuid.UUID, body: ConsentIn, ctx: Context = Depends(editor)):
    item = ctx.repo.get(Consent, consent_id)
    for key, value in body.model_dump().items():
        setattr(item, key, value)
    record(ctx.repo, ctx.user_id, "consent.updated", "consent", item.id)
    return {"data": consent_service.view(item)}


@router.post("/{consent_id}/revoke", response_model=Envelope[ConsentOut])
def revoke(consent_id: uuid.UUID, ctx: Context = Depends(editor)):
    item = ctx.repo.get(Consent, consent_id)
    item.revoked_at = item.revoked_at or now()
    record(ctx.repo, ctx.user_id, "consent.revoked", "consent", item.id)
    return {"data": consent_service.view(item)}
