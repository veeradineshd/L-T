from __future__ import annotations

from typing import Optional

from app.modules.base import ModuleResult


def run_memorization_probe(
    rights_details: Optional[dict] = None,
) -> ModuleResult:
    """Module 6: Training Memorization Probe.

    Clearly distinguishes reference-work similarity from actual training-data
    memorization. Never claims training-data access when unavailable.
    """
    near_dups = (rights_details or {}).get("near_duplicates", [])
    exact_matches = (rights_details or {}).get("exact_matches", [])
    total_hits = len(near_dups) + len(exact_matches)

    return ModuleResult(
        module_name="memorization_probe",
        status="completed",
        severity="medium" if total_hits > 0 else "info",
        confidence=None,
        model_id="originx-memorization-probe",
        model_version="1.0.0",
        method="rule",
        summary=(
            f"Reference-work similarity screening found {total_hits} match(es) in the Rights Vault. "
            "Training-data memorization cannot be verified directly without model training-data access; "
            "similarity is reported strictly as a risk indicator."
        ),
        details={
            "training_data_access": False,
            "similarity_vs_memorization": "reference_similarity_only",
            "reference_exact_matches": len(exact_matches),
            "reference_near_duplicates": len(near_dups),
        },
    )
