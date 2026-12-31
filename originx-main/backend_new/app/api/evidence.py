from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.dependencies import CurrentContext, get_current_context
from app.core.exceptions import OriginXError
from app.database.connection import get_db
from app.database.models import EvidenceBundle
from app.services.evidence_service import verify_evidence_bundle

router = APIRouter(prefix="/evidence", tags=["evidence"])


@router.get("/{analysis_id}")
def get_evidence(
    analysis_id: str,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    bundle = (
        db.query(EvidenceBundle)
        .filter(EvidenceBundle.analysis_id == analysis_id, EvidenceBundle.org_id == ctx.org_id)
        .first()
    )
    if not bundle:
        raise OriginXError(404, "evidence_not_found", "Evidence bundle not found.")
    return {
        "data": {
            "id": bundle.id,
            "analysis_id": bundle.analysis_id,
            "asset_id": bundle.asset_id,
            "digest_sha256": bundle.digest_sha256,
            "signing_algorithm": bundle.signing_algorithm,
            "signature_b64": bundle.signature_b64,
            "public_key_pem": bundle.public_key_pem,
            "bundle": bundle.bundle_json,
            "created_at": bundle.created_at.isoformat(),
        }
    }


@router.post("/{analysis_id}/verify")
def verify_evidence(
    analysis_id: str,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    bundle = (
        db.query(EvidenceBundle)
        .filter(EvidenceBundle.analysis_id == analysis_id, EvidenceBundle.org_id == ctx.org_id)
        .first()
    )
    if not bundle:
        raise OriginXError(404, "evidence_not_found", "Evidence bundle not found.")
    return {"data": verify_evidence_bundle(bundle)}


@router.get("/{analysis_id}/download")
def download_evidence(
    analysis_id: str,
    format: str = Query(default="json"),
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    bundle = (
        db.query(EvidenceBundle)
        .filter(EvidenceBundle.analysis_id == analysis_id, EvidenceBundle.org_id == ctx.org_id)
        .first()
    )
    if not bundle:
        raise OriginXError(404, "evidence_not_found", "Evidence bundle not found.")
    payload = {
        "digest_sha256": bundle.digest_sha256,
        "signing_algorithm": bundle.signing_algorithm,
        "signature_b64": bundle.signature_b64,
        "public_key_pem": bundle.public_key_pem,
        "bundle": bundle.bundle_json,
    }
    return Response(
        content=json.dumps(payload, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="evidence_{analysis_id}.json"'},
    )
