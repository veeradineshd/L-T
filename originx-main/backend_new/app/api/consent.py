from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.dependencies import CurrentContext, get_current_context
from app.core.exceptions import OriginXError
from app.database.connection import get_db
from app.database.models import ConsentRecord
from app.services.audit_service import record_audit

router = APIRouter(prefix="/consent", tags=["consent"])


class ConsentCreateRequest(BaseModel):
    subject_name: str
    identity_type: str = "face"
    scope: str = "editorial"
    commercial_allowed: bool = False
    asset_id: Optional[str] = None
    expires_at: Optional[datetime] = None
    evidence_ref: Optional[str] = None


class ConsentUpdateRequest(BaseModel):
    scope: Optional[str] = None
    commercial_allowed: Optional[bool] = None
    expires_at: Optional[datetime] = None
    status: Optional[str] = None


def _serialize(c: ConsentRecord) -> dict:
    return {
        "id": c.id,
        "org_id": c.org_id,
        "subject_name": c.subject_name,
        "identity_type": c.identity_type,
        "scope": c.scope,
        "commercial_allowed": c.commercial_allowed,
        "asset_id": c.asset_id,
        "status": c.status,
        "expires_at": c.expires_at.isoformat() if c.expires_at else None,
        "revoked_at": c.revoked_at.isoformat() if c.revoked_at else None,
        "evidence_ref": c.evidence_ref,
        "created_at": c.created_at.isoformat(),
    }


@router.get("")
def list_consent(
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    items = (
        db.query(ConsentRecord)
        .filter(ConsentRecord.org_id == ctx.org_id)
        .order_by(ConsentRecord.created_at.desc())
        .all()
    )
    return {"data": [_serialize(c) for c in items], "total": len(items)}


@router.post("")
def create_consent(
    body: ConsentCreateRequest,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    rec = ConsentRecord(
        org_id=ctx.org_id,
        subject_name=body.subject_name.strip(),
        identity_type=body.identity_type,
        scope=body.scope,
        commercial_allowed=body.commercial_allowed,
        asset_id=body.asset_id,
        expires_at=body.expires_at,
        evidence_ref=body.evidence_ref,
        status="active",
    )
    db.add(rec)
    record_audit(
        db,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="consent.create",
        resource_type="consent",
        resource_id=rec.id,
        details={"subject_name": rec.subject_name, "scope": rec.scope},
    )
    db.commit()
    return {"data": _serialize(rec)}


@router.put("/{consent_id}")
def update_consent(
    consent_id: str,
    body: ConsentUpdateRequest,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    rec = db.query(ConsentRecord).filter(ConsentRecord.id == consent_id, ConsentRecord.org_id == ctx.org_id).first()
    if not rec:
        raise OriginXError(404, "consent_not_found", "Consent record not found.")
    for field in ("scope", "commercial_allowed", "expires_at", "status"):
        val = getattr(body, field)
        if val is not None:
            setattr(rec, field, val)
    record_audit(
        db,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="consent.update",
        resource_type="consent",
        resource_id=rec.id,
    )
    db.commit()
    return {"data": _serialize(rec)}


@router.post("/{consent_id}/revoke")
def revoke_consent(
    consent_id: str,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    rec = db.query(ConsentRecord).filter(ConsentRecord.id == consent_id, ConsentRecord.org_id == ctx.org_id).first()
    if not rec:
        raise OriginXError(404, "consent_not_found", "Consent record not found.")
    rec.status = "revoked"
    rec.revoked_at = datetime.now(timezone.utc)
    record_audit(
        db,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="consent.revoke",
        resource_type="consent",
        resource_id=rec.id,
    )
    db.commit()
    return {"data": _serialize(rec)}
