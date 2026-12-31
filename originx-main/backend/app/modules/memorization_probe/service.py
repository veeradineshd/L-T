"""Module 6. Near-copy candidates among the organisation's reference works.

Two capabilities are kept apart. Reference-work similarity is a real check against the Rights Vault. Model
training memorization analysis needs access to a model and its training data, which this backend does not
have, so it is always reported unavailable. A near copy never shows training-data membership, and a reference similarity check is reported only when a real
Rights Vault comparison ran.
"""
from app.modules.base import Finding, ModuleInput, ModuleOutput

NAME = "memorization_probe"


def analyse(inp: ModuleInput) -> ModuleOutput:
    out = ModuleOutput(module=NAME, model_name="reference-work similarity (rights_radar results)",
                       model_version="reference-1.0", limitations=[
        "Only the organisation's reference assets are searched.",
        "A near copy does not show that a work was in any model's training data.",
        "No model under test was supplied, so memorization in a model was not analysed."])
    out.record("model_training_memorization_analysis", False,
               "Model-training memorization analysis not performed: no model under test or training-data access.")
    if inp.kind not in ("image", "video", "audio", "document"):
        out.status = "not_applicable"
        return out
    rights = inp.previous.get("rights_radar") or {}
    scores = rights.get("scores") or {}
    # A reference similarity check ran only when the Rights Vault comparison completed at least one comparison.
    # An empty, unusable or failed vault is never a successful reference check.
    usable = (rights.get("status") in ("completed", "partial") and scores.get("comparisons_completed", 0) > 0
              and str(scores.get("rights_vault_state", "")).startswith(("compared_", "partially_compared")))
    reason = None
    if not usable:
        state = scores.get("rights_vault_state", "not_run")
        reason = f"Reference similarity was not checked (Rights Vault state: {state})."
    out.record("reference_similarity_check", bool(usable), reason)
    if usable:
        for f in rights.get("findings", []):
            if f["code"] != "RIGHTS_MATCH":
                continue
            s = f["data"].get("scores", {})
            if s.get("exact") == 1 or s.get("perceptual", 0) >= 0.9:
                out.findings.append(Finding(code="NEAR_COPY_CANDIDATE", severity="info", data=f["data"],
                                            message=f"Near-copy candidate of '{f['data']['title']}'"))
    out.scores = {"near_copy_candidates": len(out.findings), "reference_similarity_checked": bool(usable),
                  "training_membership_evidence": False}
    return out.settle()
