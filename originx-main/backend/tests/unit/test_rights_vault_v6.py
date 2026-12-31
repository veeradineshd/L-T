"""Rights Vault states. A comparison capability completes only after a real comparison ran; an empty, invalid or
unsupported vault can never produce a clean rights check."""
import hashlib
import numpy as np
import pytest
from PIL import Image
from app.modules.base import ModuleInput
from app.modules.memorization_probe.service import analyse as memorization
from app.modules.rights_radar import service as rr
from app.modules.rights_radar.fingerprint import fingerprint
from tests.conftest import image_bytes


@pytest.fixture
def image_file(tmp_path):
    path = tmp_path / "query.png"
    path.write_bytes(image_bytes(3))
    return path


def inp_for(path, references):
    return ModuleInput(path=str(path), kind="image", filename=path.name,
                       sha256=hashlib.sha256(path.read_bytes()).hexdigest(), references=references)


def ref_from(path, kind="image", rid="ref-1", **overrides):
    ref = {"id": rid, "title": "Reference", "owner": "Owner", "licence_status": "licensed",
           "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "fingerprint": fingerprint(str(path), kind)}
    ref.update(overrides)
    return ref


def methods_completed(out):
    return set(out.capabilities_completed)


def test_empty_vault_completes_no_comparison(image_file):
    out = rr.analyse(inp_for(image_file, []))
    assert out.scores["rights_vault_state"] == "no_references"
    assert not {"exact_hash", "perceptual_hash", "orb_matching"} & methods_completed(out)
    assert out.scores["references_compared"] == 0 and out.scores["comparisons_completed"] == 0
    assert out.status == "unavailable"


def test_empty_vault_fails_memorization_reference_check(image_file):
    rights = rr.analyse(inp_for(image_file, [])).model_dump(mode="json")
    out = memorization(ModuleInput(path=str(image_file), kind="image", filename="q.png", sha256="0" * 64,
                                   previous={"rights_radar": rights}))
    assert "reference_similarity_check" not in methods_completed(out)
    assert out.scores["reference_similarity_checked"] is False


def test_identical_reference_is_a_completed_strong_match(image_file):
    out = rr.analyse(inp_for(image_file, [ref_from(image_file, licence_status="unknown")]))
    assert out.scores["rights_vault_state"] == "compared_strong_match"
    assert {"exact_hash", "perceptual_hash", "orb_matching"} <= methods_completed(out)
    assert out.scores["references_compared"] == 1
    assert any(f.code == "RIGHTS_MATCH" and f.severity == "high" for f in out.findings)
    licensed = rr.analyse(inp_for(image_file, [ref_from(image_file, licence_status="licensed")]))
    assert all(f.severity == "info" for f in licensed.findings if f.code == "RIGHTS_MATCH")


def test_different_reference_is_a_completed_no_match_not_a_pass(image_file, tmp_path):
    other = tmp_path / "other.png"
    Image.fromarray(np.full((96, 96, 3), 255, np.uint8)).save(other)
    out = rr.analyse(inp_for(image_file, [ref_from(other)]))
    assert out.scores["rights_vault_state"] == "compared_no_match"
    assert "exact_hash" in methods_completed(out)
    assert out.scores["references_compared"] == 1
    assert "does not show the content is copyright-safe" in " ".join(out.limitations)


def test_invalid_reference_record_makes_the_vault_unavailable(image_file):
    bad = {"id": "bad-1", "title": "x", "owner": "y", "licence_status": "unknown", "sha256": "not-a-hash",
           "fingerprint": {}}
    out = rr.analyse(inp_for(image_file, [bad]))
    assert out.scores["rights_vault_state"] == "references_unavailable"
    assert out.scores["references_invalid"] == 1
    assert not {"exact_hash", "perceptual_hash"} & methods_completed(out)


def test_malformed_fingerprint_is_invalid_not_ignored(image_file, tmp_path):
    ref = ref_from(image_file, rid="bad-fp", fingerprint="not a dict")
    out = rr.analyse(inp_for(image_file, [ref]))
    assert out.scores["rights_vault_state"] == "references_unavailable"
    assert out.scores["references_invalid"] == 1


def test_unsupported_reference_fingerprint_does_not_complete_visual_methods(image_file, tmp_path):
    audio_like = {"kind": "audio", "audio": [0.1] * 40}
    ref = ref_from(image_file, rid="audio-ref", fingerprint=audio_like)
    out = rr.analyse(inp_for(image_file, [ref]))
    assert out.scores["methods_executed"] == ["exact"]
    assert "exact_hash" in methods_completed(out)
    assert "perceptual_hash" not in methods_completed(out) and "orb_matching" not in methods_completed(out)


def test_failed_comparison_is_not_reported_as_no_match(image_file, monkeypatch):
    def boom(*_a, **_k):
        raise ValueError("descriptor length mismatch")

    monkeypatch.setattr(rr, "compare", boom)
    out = rr.analyse(inp_for(image_file, [ref_from(image_file)]))
    assert out.scores["rights_vault_state"] == "comparison_failed"
    assert out.scores["references_failed"] == 1
    assert not methods_completed(out) & {"exact_hash", "perceptual_hash", "orb_matching"}
    assert out.scores["rights_vault_state"] != "compared_no_match"


def test_partial_failure_is_disclosed(image_file, tmp_path, monkeypatch):
    good = ref_from(image_file, rid="good")
    bad = ref_from(image_file, rid="will-fail")
    real = rr.compare

    def selective(mine, ref, exact):
        if ref is bad["fingerprint"]:
            raise ValueError("boom")
        return real(mine, ref, exact)

    monkeypatch.setattr(rr, "compare", selective)
    out = rr.analyse(inp_for(image_file, [good, bad]))
    assert out.scores["rights_vault_state"] == "partially_compared_with_failures"
    assert out.scores["references_compared"] == 1 and out.scores["references_failed"] == 1


def test_reference_outcomes_keep_per_reference_evidence(image_file, tmp_path):
    out = rr.analyse(inp_for(image_file, [ref_from(image_file, rid="r-1")]))
    outcome = out.scores["reference_outcomes"][0]
    assert outcome["reference_id"] == "r-1" and outcome["status"] == "compared"
    assert "exact" in outcome["methods_executed"]


def test_memorization_completes_only_with_a_real_comparison(image_file):
    rights = rr.analyse(inp_for(image_file, [ref_from(image_file)])).model_dump(mode="json")
    out = memorization(ModuleInput(path=str(image_file), kind="image", filename="q.png", sha256="0" * 64,
                                   previous={"rights_radar": rights}))
    assert "reference_similarity_check" in methods_completed(out)
    assert "model_training_memorization_analysis" not in methods_completed(out)
    assert out.scores["training_membership_evidence"] is False
