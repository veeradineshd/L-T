from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.database.models import ConsentRecord
from app.modules.base import ModuleResult


def run_identity_consent(
    db: Session,
    org_id: str,
    asset_id: str,
    intended_use: str = "editorial",
) -> ModuleResult:
    """Module 5: Identity and Consent Verification.

    Checks recorded consent permissions against the intended use, commercial flag,
    expiry, and revocation status. Never claims a person's identity is verified
    merely from a face detector.
    """
    now = datetime.now(timezone.utc)
    records = (
        db.query(ConsentRecord)
        .filter(
            ConsentRecord.org_id == org_id,
            (ConsentRecord.asset_id == asset_id) | (ConsentRecord.asset_id.is_(None)),
        )
        .all()
    )

    active: List[Dict[str, Any]] = []
    expired_or_revoked: List[Dict[str, Any]] = []
    scope_mismatches: List[Dict[str, Any]] = []

    is_commercial = intended_use.lower() in {"commercial", "advertising", "marketing", "sponsored"}

    for rec in records:
        exp = rec.expires_at
        if exp and exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        is_expired = exp is not None and exp < now
        if rec.status == "revoked" or is_expired:
            expired_or_revoked.append(
                {
                    "consent_id": rec.id,
                    "subject_name": rec.subject_name,
                    "status": "expired" if is_expired and rec.status != "revoked" else rec.status,
                    "identity_type": rec.identity_type,
                }
            )
            continue

        if is_commercial and not rec.commercial_allowed:
            scope_mismatches.append(
                {
                    "consent_id": rec.id,
                    "subject_name": rec.subject_name,
                    "reason": "commercial_use_not_permitted",
                    "scope": rec.scope,
                }
            )
        else:
            active.append(
                {
                    "consent_id": rec.id,
                    "subject_name": rec.subject_name,
                    "identity_type": rec.identity_type,
                    "scope": rec.scope,
                    "commercial_allowed": rec.commercial_allowed,
                }
            )

    if scope_mismatches:
        severity = "high"
    elif expired_or_revoked and not active:
        severity = "medium"
    else:
        severity = "info"

    summary = (
        f"Evaluated {len(records)} consent record(s) for intended_use='{intended_use}': "
        f"{len(active)} active & valid, {len(scope_mismatches)} scope mismatch(es), "
        f"{len(expired_or_revoked)} expired/revoked. "
        "Automated face/voice biometric identity matching is not claimed without explicit identity verification."
    )

    return ModuleResult(
        module_name="identity_consent",
        status="completed",
        severity=severity,
        confidence=None,
        model_id="originx-consent-verifier",
        model_version="1.0.0",
        method="rule",
        summary=summary,
        details={
            "intended_use": intended_use,
            "active_consents": active,
            "scope_mismatches": scope_mismatches,
            "expired_or_revoked": expired_or_revoked,
            "biometric_face_detector": "not_enabled_privacy_safe",
        },
    )
