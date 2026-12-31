from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any, Dict

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.models import AnalysisJob, Asset, EvidenceBundle, ModuleFinding
from app.utils.signatures import canonical_json_bytes, load_or_create_signing_key, sign_payload, verify_signature


def generate_evidence_bundle(
    db: Session,
    *,
    org_id: str,
    job: AnalysisJob,
    asset: Asset,
    policy_checksum: str = "",
) -> EvidenceBundle:
    existing = db.query(EvidenceBundle).filter(EvidenceBundle.analysis_id == job.id).first()
    if existing:
        return existing

    findings = (
        db.query(ModuleFinding)
        .filter(ModuleFinding.analysis_id == job.id, ModuleFinding.org_id == org_id)
        .all()
    )

    bundle_payload: Dict[str, Any] = {
        "analysis_id": job.id,
        "asset_id": asset.id,
        "org_id": org_id,
        "asset_sha256": asset.sha256,
        "asset_filename": asset.filename,
        "analysis_timestamp": datetime.now(timezone.utc).isoformat(),
        "decision": job.decision,
        "decision_reason": job.decision_reason,
        "policy_version": job.policy_version,
        "policy_checksum": policy_checksum,
        "region": job.region,
        "intended_use": job.intended_use,
        "modules": [
            {
                "module_name": f.module_name,
                "status": f.status,
                "severity": f.severity,
                "confidence": f.confidence,
                "model_id": f.model_id,
                "model_version": f.model_version,
                "method": f.method,
                "summary": f.summary,
                "details": f.details,
            }
            for f in findings
        ],
    }

    digest = hashlib.sha256(canonical_json_bytes(bundle_payload)).hexdigest()
    settings = get_settings()
    key = load_or_create_signing_key(settings.storage_path / "evidence_signing_key.pem")
    signature_b64, public_key_pem = sign_payload(key, bundle_payload)

    bundle = EvidenceBundle(
        org_id=org_id,
        analysis_id=job.id,
        asset_id=asset.id,
        bundle_json=bundle_payload,
        digest_sha256=digest,
        signature_b64=signature_b64,
        signing_algorithm="Ed25519",
        public_key_pem=public_key_pem,
    )
    db.add(bundle)
    db.flush()
    return bundle


def verify_evidence_bundle(bundle: EvidenceBundle) -> Dict[str, Any]:
    recomputed = hashlib.sha256(canonical_json_bytes(bundle.bundle_json)).hexdigest()
    digest_ok = recomputed == bundle.digest_sha256
    sig_ok = verify_signature(bundle.public_key_pem, bundle.bundle_json, bundle.signature_b64)
    return {
        "analysis_id": bundle.analysis_id,
        "valid": bool(digest_ok and sig_ok),
        "digest_match": digest_ok,
        "signature_valid": sig_ok,
        "algorithm": bundle.signing_algorithm,
        "digest_sha256": bundle.digest_sha256,
    }
