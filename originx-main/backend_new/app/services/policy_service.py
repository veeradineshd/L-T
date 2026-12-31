from __future__ import annotations

from sqlalchemy.orm import Session

from app.database.models import PolicyDefinition
from app.modules.policy_compliance.engine import compute_policy_checksum

DEFAULT_POLICIES = [
    {
        "code": "india_it_rules_illustrative",
        "name": "India Synthetic Media & Rights Policy (Illustrative)",
        "region": "india",
        "version": "1.0.0",
        "is_illustrative": True,
        "rules": {
            "checks": [
                {
                    "id": "no_exact_protected_match",
                    "field": "rights_radar.protected_hits_count",
                    "operator": "max",
                    "value": 0,
                    "on_fail": "BLOCK",
                    "message": "Protected Rights Vault match detected; clearance required before publication.",
                },
                {
                    "id": "no_consent_scope_mismatch",
                    "field": "identity_consent.scope_mismatch_count",
                    "operator": "max",
                    "value": 0,
                    "on_fail": "BLOCK",
                    "message": "Recorded consent does not cover the intended commercial use.",
                },
                {
                    "id": "metadata_completed",
                    "field": "metadata_forensics.status",
                    "operator": "eq",
                    "value": "completed",
                    "on_fail": "FLAG",
                    "message": "Metadata forensics must complete before GO decision.",
                },
            ]
        },
        "rego_source": (
            "package originx.compliance\n"
            "default decision = \"GO\"\n"
            "decision = \"BLOCK\" { input.facts.rights_radar.protected_hits_count > 0 }\n"
            "decision = \"BLOCK\" { input.facts.identity_consent.scope_mismatch_count > 0 }\n"
        ),
    },
    {
        "code": "eu_ai_act_illustrative",
        "name": "EU Transparency & Consent Policy (Illustrative)",
        "region": "eu",
        "version": "1.0.0",
        "is_illustrative": True,
        "rules": {
            "checks": [
                {
                    "id": "no_exact_protected_match",
                    "field": "rights_radar.protected_hits_count",
                    "operator": "max",
                    "value": 0,
                    "on_fail": "BLOCK",
                    "message": "EU policy: protected copyright reference match requires clearance.",
                },
                {
                    "id": "no_consent_scope_mismatch",
                    "field": "identity_consent.scope_mismatch_count",
                    "operator": "max",
                    "value": 0,
                    "on_fail": "BLOCK",
                    "message": "EU policy: consent scope mismatch detected.",
                },
            ]
        },
        "rego_source": "package originx.compliance\n# Illustrative EU transparency policy\n",
    },
    {
        "code": "us_baseline_illustrative",
        "name": "US Pre-Publication Compliance Policy (Illustrative)",
        "region": "us",
        "version": "1.0.0",
        "is_illustrative": True,
        "rules": {
            "checks": [
                {
                    "id": "no_exact_protected_match",
                    "field": "rights_radar.protected_hits_count",
                    "operator": "max",
                    "value": 0,
                    "on_fail": "FLAG",
                    "message": "US policy: Rights Vault match requires human legal review.",
                },
            ]
        },
        "rego_source": "package originx.compliance\n# Illustrative US baseline policy\n",
    },
]


def ensure_default_policies(db: Session, org_id: str) -> None:
    existing = db.query(PolicyDefinition).filter(PolicyDefinition.org_id == org_id).count()
    if existing > 0:
        return
    for spec in DEFAULT_POLICIES:
        checksum = compute_policy_checksum(spec["rules"], spec.get("rego_source"))
        db.add(
            PolicyDefinition(
                org_id=org_id,
                code=spec["code"],
                name=spec["name"],
                region=spec["region"],
                version=spec["version"],
                is_illustrative=spec["is_illustrative"],
                is_active=True,
                rules=spec["rules"],
                rego_source=spec.get("rego_source"),
                checksum=checksum,
            )
        )
    db.flush()
