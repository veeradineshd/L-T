"""Module 4. Similarity against the organisation's Rights Vault. Similarity is not infringement.

A comparison capability is completed only when its comparison actually ran against at least one usable reference
and no attempted comparison of that method failed. Hashing a query, computing an embedding or loading a vault is not
a comparison. An empty or unusable vault is never reported as a clean check.

Vault states (scores.rights_vault_state):
  no_references                       the organisation has no reference assets
  references_unavailable              references exist but none could be used (invalid records)
  comparison_failed                   usable references exist, but no comparison completed
  compared_strong_match               comparisons completed; at least one strong match
  compared_possible_match             comparisons completed; at least one possible match
  compared_no_match                   comparisons completed; no match above threshold
  partially_compared_with_failures    some comparisons completed and some failed
"""
import faiss
import imagehash
import numpy as np
from app.modules.base import Finding, ModuleInput, ModuleOutput
from app.modules.rights_radar.fingerprint import fingerprint, logo_match

NAME = "rights_radar"
METHODS = ("exact", "perceptual", "orb", "audio", "composition", "style")
SHA256_LEN = 64


def cosine(query: list[float], vector: list[float]) -> float:
    if len(query) != len(vector) or not query:
        raise ValueError("descriptor length mismatch")
    index = faiss.IndexFlatIP(len(query))
    index.add(np.array([vector], np.float32))
    return float(index.search(np.array([query], np.float32), 1)[0][0][0])


def _valid_reference(ref) -> bool:
    return (isinstance(ref, dict) and bool(ref.get("id")) and isinstance(ref.get("sha256"), str)
            and len(ref["sha256"]) == SHA256_LEN and all(c in "0123456789abcdef" for c in ref["sha256"].lower()))


def comparable_methods(mine: dict, ref_fp: dict, exact: bool) -> list[str]:
    """Methods that can really run between this query and this reference.

    Exact hashing always runs against a valid reference; a mismatch is a genuine no-match result, not an absence of
    comparison. `exact` only says whether the hashes are equal.
    """
    methods = ["exact"]
    if mine.get("kind") != ref_fp.get("kind"):
        return methods
    frames_m, frames_r = mine.get("frames") or [], ref_fp.get("frames") or []
    if any(f.get("phash") for f in frames_m) and any(f.get("phash") for f in frames_r):
        methods.append("perceptual")
    if any(f.get("orb") for f in frames_m) and any(f.get("orb") for f in frames_r):
        methods.append("orb")
    if any(f.get("composition") for f in frames_m) and any(f.get("composition") for f in frames_r):
        methods.extend(["composition", "style"])
    if mine.get("audio") and ref_fp.get("audio"):
        methods.append("audio")
    return methods


def compare(mine: dict, ref: dict, exact: bool) -> dict:
    """Run only the comparable methods. Returns scores for the methods that ran (others are absent)."""
    ran = comparable_methods(mine, ref, exact)
    s = {m: 0.0 for m in ran}
    if "exact" in ran:
        s["exact"] = 1.0 if exact else 0.0
    for a in mine.get("frames", []) if "perceptual" in ran or "orb" in ran or "composition" in ran else []:
        for b in ref.get("frames", []):
            if "perceptual" in ran and a.get("phash") and b.get("phash"):
                distance = imagehash.hex_to_hash(a["phash"]) - imagehash.hex_to_hash(b["phash"])
                s["perceptual"] = max(s["perceptual"], 1 - distance / 64)
            if "orb" in ran and a.get("orb") and b.get("orb"):
                s["orb"] = max(s["orb"], logo_match(a["orb"], b["orb"]))
            if "composition" in ran and a.get("composition") and b.get("composition"):
                s["composition"] = max(s["composition"], cosine(a["composition"], b["composition"]))
                s["style"] = max(s["style"], cosine(a["style"], b["style"]))
    if "audio" in ran:
        s["audio"] = cosine(mine["audio"], ref["audio"])
    return {k: round(float(v), 4) for k, v in s.items()}


def analyse(inp: ModuleInput) -> ModuleOutput:
    out = ModuleOutput(module=NAME, model_name="SHA-256 / pHash / ORB / MFCC fingerprints", model_version="fingerprint-1.0",
                       limitations=["Similarity does not establish legal infringement. Style and composition scores are coarse."])
    if inp.kind == "document":
        out.limitations.append("Documents are matched by exact hash only.")
    if inp.kind in ("image", "video"):
        out.record("semantic_embedding_clip", False,
                   "CLIP semantic similarity not performed: no validated CLIP adapter or model is installed.")
        out.record("semantic_embedding_dinov2", False,
                   "DINOv2 semantic similarity not performed: no validated DINOv2 adapter or model is installed.")

    references = inp.references or []
    mine = fingerprint(inp.path, inp.kind)
    matches, outcomes = [], []
    method_completed = {m: 0 for m in METHODS}
    method_failed = {m: 0 for m in METHODS}
    usable = invalid = failed_refs = 0

    for ref in references:
        rid = ref.get("id") if isinstance(ref, dict) else None
        if not _valid_reference(ref):
            invalid += 1
            outcomes.append({"reference_id": rid, "status": "invalid_record",
                             "reason": "reference record is missing an id or a valid SHA-256"})
            continue
        exact = ref["sha256"].lower() == inp.sha256.lower()
        ref_fp = ref.get("fingerprint")
        if ref_fp is not None and not isinstance(ref_fp, dict):
            invalid += 1
            outcomes.append({"reference_id": rid, "status": "invalid_record", "reason": "malformed fingerprint"})
            continue
        ref_fp = ref_fp or {}
        try:
            s = compare(mine, ref_fp, exact)
        except (ValueError, KeyError, TypeError) as exc:
            failed_refs += 1
            outcomes.append({"reference_id": rid, "status": "comparison_failed",
                             "reason": f"comparison raised {type(exc).__name__}"})
            for m in comparable_methods(mine, ref_fp, exact):
                method_failed[m] += 1
            continue
        usable += 1
        ran = list(s.keys())
        for m in ran:
            method_completed[m] += 1
        strong = s.get("exact") == 1 or s.get("perceptual", 0) >= 0.875 or s.get("orb", 0) >= 0.4
        weak = (s.get("perceptual", 0) >= 0.75 or s.get("orb", 0) >= 0.15 or s.get("audio", 0) >= 0.98
                or s.get("composition", 0) >= 0.9)
        outcomes.append({"reference_id": rid, "status": "compared", "methods_executed": ran,
                         "max_similarity": max(s.values(), default=0.0),
                         "match": "strong" if strong else "possible" if weak else "none"})
        if strong or weak:
            matches.append({"reference_id": rid, "title": ref.get("title"), "owner": ref.get("owner"),
                            "licence_status": ref.get("licence_status"), "scores": s,
                            "strength": "strong" if strong else "possible",
                            "similarity": max(s.get("exact", 0), s.get("perceptual", 0),
                                              s.get("orb", 0) if strong else 0),
                            "comparison_methods": ran, "evidence_ref": f"rights_assets/{rid}"})

    # Capability completion: only methods that ran for usable references, with no failure of that method.
    completed_methods = {m for m in METHODS if method_completed[m] > 0 and method_failed[m] == 0}
    caps = {"exact_hash": ("exact", True), "perceptual_hash": ("perceptual", inp.kind in ("image", "video")),
            "orb_matching": ("orb", inp.kind in ("image", "video")),
            "audio_fingerprint": ("audio", inp.kind == "audio")}
    for cap, (method, applies) in caps.items():
        if not applies:
            continue
        if method in completed_methods:
            out.record(cap, True)
        else:
            if not references:
                why = "The Rights Vault is empty: no reference was compared."
            elif usable == 0:
                why = "No usable reference was compared for this method."
            else:
                why = "This method did not complete for the usable references."
            if method_failed[method]:
                why += f" {method_failed[method]} comparison(s) failed."
            out.record(cap, False, why)

    if not references:
        state = "no_references"
    elif usable == 0:
        state = "comparison_failed" if failed_refs else "references_unavailable"
    elif failed_refs:
        state = "partially_compared_with_failures"
    elif any(m["strength"] == "strong" for m in matches):
        state = "compared_strong_match"
    elif matches:
        state = "compared_possible_match"
    else:
        state = "compared_no_match"

    for m in sorted(matches, key=lambda m: -m["similarity"]):
        licensed = m["licence_status"] in ("licensed", "owned", "public_domain")
        severity = "info" if licensed else "high" if m["strength"] == "strong" else "review"
        out.findings.append(Finding(code="RIGHTS_MATCH", severity=severity, data=m,
                                    message=f"{m['strength'].title()} similarity to '{m['title']}'"))
    if state == "compared_no_match":
        out.limitations.append("No match above threshold in the Rights Vault. This does not show the content is copyright-safe.")
    out.scores = {"rights_vault_state": state, "references_total": len(references),
                  "references_compared": usable, "references_invalid": invalid, "references_failed": failed_refs,
                  "comparisons_completed": sum(method_completed.values()),
                  "comparisons_failed": sum(method_failed.values()),
                  "methods_executed": sorted(m for m in METHODS if method_completed[m]),
                  "methods_failed": sorted(m for m in METHODS if method_failed[m]),
                  "matches_strong": sum(1 for m in matches if m["strength"] == "strong"),
                  "matches_possible": sum(1 for m in matches if m["strength"] == "possible"),
                  "reference_outcomes": outcomes,
                  "max_similarity": max((m["similarity"] for m in matches), default=0.0)}
    return out.settle()
