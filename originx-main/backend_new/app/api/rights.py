from __future__ import annotations

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.dependencies import CurrentContext, get_current_context
from app.core.exceptions import OriginXError
from app.database.connection import get_db
from app.database.models import RightsReference
from app.services.audit_service import record_audit
from app.utils.file_validation import safe_resolve_storage_path, sanitize_filename
from app.utils.hashing import compute_phash, sha256_bytes

router = APIRouter(prefix="/rights", tags=["rights"])


class RightsUpdateRequest(BaseModel):
    title: Optional[str] = None
    owner: Optional[str] = None
    licence_status: Optional[str] = None
    notes: Optional[str] = None


def _serialize(r: RightsReference) -> dict:
    return {
        "id": r.id,
        "org_id": r.org_id,
        "title": r.title,
        "owner": r.owner,
        "licence_status": r.licence_status,
        "sha256": r.sha256,
        "phash": r.phash,
        "notes": r.notes,
        "created_at": r.created_at.isoformat(),
    }


@router.get("")
def list_rights(
    q: Optional[str] = Query(default=None),
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    query = db.query(RightsReference).filter(RightsReference.org_id == ctx.org_id)
    if q:
        query = query.filter(
            (RightsReference.title.ilike(f"%{q}%")) | (RightsReference.owner.ilike(f"%{q}%"))
        )
    items = query.order_by(RightsReference.created_at.desc()).all()
    return {"data": [_serialize(r) for r in items], "total": len(items)}


@router.post("")
async def create_rights(
    title: str = Form(...),
    owner: str = Form(...),
    licence_status: str = Form("protected"),
    notes: Optional[str] = Form(default=None),
    file: Optional[UploadFile] = File(default=None),
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    sha256 = None
    phash = None
    storage_key = None

    if file is not None:
        settings = get_settings()
        raw = await file.read()
        if raw:
            safe_name = sanitize_filename(file.filename or "reference.bin")
            ref_id = str(uuid.uuid4())
            storage_key = f"{ctx.org_id}/rights/{ref_id}_{safe_name}"
            dest = safe_resolve_storage_path(settings.storage_path, storage_key)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(raw)
            sha256 = sha256_bytes(raw)
            phash = compute_phash(dest)

    ref = RightsReference(
        org_id=ctx.org_id,
        title=title.strip(),
        owner=owner.strip(),
        licence_status=licence_status,
        sha256=sha256,
        phash=phash,
        storage_key=storage_key,
        notes=notes,
    )
    db.add(ref)
    record_audit(
        db,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="rights.create",
        resource_type="rights_reference",
        resource_id=ref.id,
        details={"title": ref.title, "licence_status": ref.licence_status},
    )
    db.commit()
    return {"data": _serialize(ref)}


@router.put("/{rights_id}")
def update_rights(
    rights_id: str,
    body: RightsUpdateRequest,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    ref = db.query(RightsReference).filter(RightsReference.id == rights_id, RightsReference.org_id == ctx.org_id).first()
    if not ref:
        raise OriginXError(404, "rights_not_found", "Rights reference not found.")
    for field in ("title", "owner", "licence_status", "notes"):
        val = getattr(body, field)
        if val is not None:
            setattr(ref, field, val)
    record_audit(
        db,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="rights.update",
        resource_type="rights_reference",
        resource_id=ref.id,
    )
    db.commit()
    return {"data": _serialize(ref)}


@router.delete("/{rights_id}")
def delete_rights(
    rights_id: str,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    ref = db.query(RightsReference).filter(RightsReference.id == rights_id, RightsReference.org_id == ctx.org_id).first()
    if not ref:
        raise OriginXError(404, "rights_not_found", "Rights reference not found.")
    db.delete(ref)
    record_audit(
        db,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="rights.delete",
        resource_type="rights_reference",
        resource_id=rights_id,
    )
    db.commit()
    return {"data": {"deleted": True, "id": rights_id}}
