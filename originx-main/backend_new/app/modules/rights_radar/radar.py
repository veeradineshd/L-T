from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.database.models import RightsReference
from app.modules.base import ModuleResult
from app.utils.hashing import hamming_distance_hex


def run_rights_radar(
    db: Session,
    org_id: str,
    asset_sha256: str,
    asset_phash: Optional[str],
    phash_threshold: int = 8,
) -> ModuleResult:
    """Module 4: Rights Radar / Rights Vault.

    Checks exact SHA-256 matches and perceptual hash near-duplicates against the
    organization's Rights Vault. Similarity is reported as a risk indicator, not
    automatic proof of copyright infringement.
    """
    refs = db.query(RightsReference).filter(RightsReference.org_id == org_id).all()
    exact_matches: List[Dict[str, Any]] = []
    near_duplicates: List[Dict[str, Any]] = []

    for ref in refs:
        if ref.sha256 and ref.sha256 == asset_sha256:
            exact_matches.append(
                {
                    "reference_id": ref.id,
                    "title": ref.title,
                    "owner": ref.owner,
                    "licence_status": ref.licence_status,
                    "match_type": "exact_sha256",
                }
            )
        elif asset_phash and ref.phash:
            dist = hamming_distance_hex(asset_phash, ref.phash)
            if dist is not None and dist <= phash_threshold:
                near_duplicates.append(
                    {
                        "reference_id": ref.id,
                        "title": ref.title,
                        "owner": ref.owner,
                        "licence_status": ref.licence_status,
                        "match_type": "perceptual_hash",
                        "hamming_distance": dist,
                    }
                )

    protected_hits = [
        m for m in (exact_matches + near_duplicates) if m["licence_status"] in {"protected", "restricted"}
    ]
    if protected_hits:
        severity = "high" if any(m["match_type"] == "exact_sha256" for m in protected_hits) else "medium"
    elif exact_matches or near_duplicates:
        severity = "low"
    else:
        severity = "info"

    summary = (
        f"Checked {len(refs)} Rights Vault reference(s): "
        f"{len(exact_matches)} exact SHA-256 match(es), {len(near_duplicates)} near-duplicate(s). "
        "Similarity is a risk indicator, not automatic proof of infringement."
    )

    return ModuleResult(
        module_name="rights_radar",
        status="completed",
        severity=severity,
        confidence=None,
        model_id="originx-rights-radar",
        model_version="1.0.0",
        method="cryptographic",
        summary=summary,
        details={
            "references_checked": len(refs),
            "exact_matches": exact_matches,
            "near_duplicates": near_duplicates,
            "semantic_search_status": "unavailable_faiss_optional",
            "protected_hits_count": len(protected_hits),
        },
    )
