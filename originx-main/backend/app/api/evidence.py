import uuid
from typing import Literal
from fastapi import APIRouter, Depends, Response
from app.core.dependencies import Context, context
from app.core.exceptions import NotFound
from app.database.models import Asset, Evidence, Job
from app.schemas.asset import Envelope
from app.schemas.evidence import Verification
from app.services import asset_service, evidence_service

router = APIRouter(prefix="/evidence", tags=["evidence"])


def load(ctx: Context, analysis_id) -> Evidence:
    ctx.repo.get(Job, analysis_id)
    rows = ctx.repo.all(Evidence, Evidence.job_id == analysis_id)
    if not rows:
        raise NotFound("Evidence is not ready")
    return rows[0]


@router.get("/{analysis_id}")
def get(analysis_id: uuid.UUID, ctx: Context = Depends(context)):
    e = load(ctx, analysis_id)
    return {"success": True, "data": {"bundle": e.bundle, "digest": e.digest, "signature": e.signature,
                                      "public_key": e.public_key}}


@router.get("/{analysis_id}/download")
def download(analysis_id: uuid.UUID, format: Literal["json", "pdf", "zip"] = "zip", ctx: Context = Depends(context)):
    data, mime = evidence_service.export(load(ctx, analysis_id), format)
    return Response(data, media_type=mime,
                    headers={"Content-Disposition": f'attachment; filename="originx-{analysis_id}.{format}"'})


@router.post("/{analysis_id}/verify", response_model=Envelope[Verification])
def verify(analysis_id: uuid.UUID, ctx: Context = Depends(context)):
    e = load(ctx, analysis_id)
    asset = ctx.repo.get(Asset, uuid.UUID(e.bundle["asset"]["id"]))
    intact = asset_service.verify_integrity(asset) and asset.sha256 == e.bundle["asset"]["sha256"]
    return {"data": {**evidence_service.verify(e.bundle, e.digest, e.signature, e.public_key),
                     "asset_integrity": intact}}
