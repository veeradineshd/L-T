"""Capability accounting for all eight modules.

The central invariant: no module reports full coverage while an expected capability did not execute, and any
unavailable capability is visible in the output. Specific tests pin each module's distinctions.
"""
import shutil
import uuid
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
from app.modules import policy_compliance
from app.modules.base import ModuleInput, ModuleOutput
from app.modules.policy_compliance import service as pc
from app.modules.registry import PIPELINE
from app.services.analysis_service import decide
from reportlab.pdfgen.canvas import Canvas
from tests.conftest import image_bytes

requires_opa = pytest.mark.skipif(shutil.which("opa") is None, reason="opa binary not installed")
MODULES = [name for name, _ in PIPELINE]


@pytest.fixture(scope="module")
def samples(tmp_path_factory):
    import cv2
    d = tmp_path_factory.mktemp("samples")
    (d / "a.png").write_bytes(image_bytes(11))
    sf.write(d / "a.wav", np.sin(np.linspace(0, 3000, 48000)) * 0.4, 16000)
    writer = cv2.VideoWriter(str(d / "v.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), 10, (160, 120))
    for i in range(30):
        writer.write(np.full((120, 160, 3), i * 8, np.uint8))
    writer.release()
    pdf = Canvas(str(d / "d.pdf"))
    pdf.drawString(50, 700, "hello")
    pdf.save()
    return {"image": (d / "a.png", "image"), "audio": (d / "a.wav", "audio"),
            "video": (d / "v.mp4", "video"), "document": (d / "d.pdf", "document")}


def vault_for(path: Path, kind: str) -> list[dict]:
    """A one-asset Rights Vault holding this exact file. Used so comparisons really run in these tests."""
    import hashlib
    from app.modules.rights_radar.fingerprint import fingerprint
    return [{"id": "ref-1", "title": "Reference", "owner": "Test owner", "licence_status": "licensed",
             "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "fingerprint": fingerprint(str(path), kind)}]


def run(path: Path, kind: str, tmp: Path, declared=None, consents=None, policy=None, references=None) -> dict:
    inp = ModuleInput(path=str(path), kind=kind, filename=path.name, sha256="0" * 64, declared=declared or {},
                      consents=consents or [], policy=policy or {}, region="india", references=references or [])
    for name, fn in PIPELINE:
        inp.previous[name] = fn(inp).model_dump(mode="json")
    return inp.previous


# ---------- the central invariant ----------

@pytest.mark.parametrize("kind", ["image", "video", "audio", "document"])
@pytest.mark.parametrize("module", MODULES)
def test_no_module_reports_full_coverage_when_an_expected_capability_did_not_run(samples, tmp_path, kind, module):
    path, k = samples[kind]
    outputs = run(path, k, tmp_path)
    out = outputs[module]
    assert out["status"] != "failed", out.get("limitations")
    expected = set(out["capabilities_attempted"])
    completed = set(out["capabilities_completed"])
    unavailable = set(out["capabilities_unavailable"])
    assert unavailable <= expected, "every unavailable capability must be an attempted capability"
    assert completed <= expected
    if unavailable:
        assert out["coverage"] is not None and out["coverage"] < 1.0
        assert out["status"] in ("partial", "unavailable")
    if out["coverage"] == 1.0:
        assert not unavailable and completed == expected
    if out["status"] == "completed" and out["coverage"] is not None:
        assert out["coverage"] == 1.0
    if expected and not completed:
        assert out["status"] in ("unavailable", "failed", "demo")


@pytest.mark.parametrize("module", MODULES)
def test_every_module_states_model_or_algorithm_and_limitations(samples, tmp_path, module):
    path, k = samples["image"]
    out = run(path, k, tmp_path)[module]
    assert out["limitations"], f"{module} must state its limitations"
    assert out["model_version"]


# ---------- 1. metadata forensics ----------

def test_metadata_distinguishes_four_capabilities_for_images(samples, tmp_path):
    path, k = samples["image"]
    out = run(path, k, tmp_path)["metadata_forensics"]
    assert {"exif_checks", "timestamp_checks", "content_consistency_checks", "prnu_camera_attribution"} <= set(
        out["capabilities_attempted"])
    assert "prnu_camera_attribution" in out["capabilities_unavailable"]
    assert out["status"] == "partial" and out["coverage"] < 1.0


def test_metadata_does_not_attempt_content_checks_for_audio(samples, tmp_path):
    path, k = samples["audio"]
    out = run(path, k, tmp_path)["metadata_forensics"]
    assert "content_consistency_checks" not in out["capabilities_attempted"]
    assert "prnu_camera_attribution" not in out["capabilities_attempted"]


# ---------- 2. synthesis localization ----------

def test_synthesis_trained_segmentation_is_never_reported_completed(samples, tmp_path):
    for kind in ("image", "video"):
        path, k = samples[kind]
        out = run(path, k, tmp_path)["synthesis_localization"]
        assert "ml_segmentation" in out["capabilities_unavailable"]
        assert "ml_segmentation" not in out["capabilities_completed"]


def test_synthesis_signal_analysis_is_completed_and_separate(samples, tmp_path):
    path, k = samples["image"]
    out = run(path, k, tmp_path)["synthesis_localization"]
    assert "ela_signal_analysis" in out["capabilities_completed"]
    assert out["model_name"].startswith("ELA")


# ---------- 3. rights radar ----------

def test_rights_discloses_missing_clip_and_dinov2(samples, tmp_path):
    path, k = samples["image"]
    out = run(path, k, tmp_path, references=vault_for(path, k))["rights_radar"]
    assert {"semantic_embedding_clip", "semantic_embedding_dinov2"} <= set(out["capabilities_unavailable"])
    assert {"exact_hash", "perceptual_hash", "orb_matching"} <= set(out["capabilities_completed"])
    assert any("CLIP" in lim for lim in out["limitations"])


def test_rights_audio_uses_audio_fingerprint_not_image_methods(samples, tmp_path):
    path, k = samples["audio"]
    out = run(path, k, tmp_path, references=vault_for(path, k))["rights_radar"]
    assert "audio_fingerprint" in out["capabilities_completed"]
    assert "perceptual_hash" not in out["capabilities_attempted"]


# ---------- 4. identity consent ----------

def test_identity_separates_detection_validation_and_matching(samples, tmp_path):
    path, k = samples["image"]
    out = run(path, k, tmp_path)["identity_consent"]
    assert {"face_detection", "consent_validation"} <= set(out["capabilities_completed"])
    assert "voice_activity_detection" not in out["capabilities_attempted"]


def test_identity_matching_never_completed_without_a_matcher(samples, tmp_path):
    consent = {"id": "c1", "person_name": "Ada", "consent_type": "face", "scope": ["publication"],
               "valid_from": __import__("datetime").datetime(2020, 1, 1, tzinfo=__import__("datetime").timezone.utc),
               "valid_until": __import__("datetime").datetime(2099, 1, 1, tzinfo=__import__("datetime").timezone.utc),
               "revoked_at": None}
    path, k = samples["image"]
    out = run(path, k, tmp_path, declared={"consent_ids": ["c1"], "usage": "publication"}, consents=[consent])[
        "identity_consent"]
    assert "identity_matching" in out["capabilities_unavailable"]
    assert out["status"] == "partial"


def test_voice_module_path_for_audio(samples, tmp_path):
    path, k = samples["audio"]
    out = run(path, k, tmp_path)["identity_consent"]
    assert "voice_activity_detection" in out["capabilities_completed"]
    assert "face_detection" not in out["capabilities_attempted"]


# ---------- 5. memorization probe ----------

def test_memorization_never_claims_model_training_analysis(samples, tmp_path):
    path, k = samples["image"]
    out = run(path, k, tmp_path, references=vault_for(path, k))["memorization_probe"]
    assert "model_training_memorization_analysis" in out["capabilities_unavailable"]
    assert "model_training_memorization_analysis" not in out["capabilities_completed"]
    assert "reference_similarity_check" in out["capabilities_completed"]
    assert out["status"] == "partial"
    assert all("training" not in f["message"].lower() or "not" in f["message"].lower()
               for f in out["findings"])


def test_memorization_unavailable_without_rights_results(samples, tmp_path):
    path, k = samples["image"]
    inp = ModuleInput(path=str(path), kind=k, filename="a.png", sha256="0" * 64)
    from app.modules.memorization_probe.service import analyse
    out = analyse(inp)
    assert out.status == "unavailable"
    assert "reference_similarity_check" in out.capabilities_unavailable


# ---------- 6. policy compliance ----------

@requires_opa
def test_policy_reports_opa_executed_and_version(samples, tmp_path):
    path, k = samples["image"]
    out = run(path, k, tmp_path)["policy_compliance"]
    assert out["scores"]["opa_executed"] is True
    assert out["scores"]["opa_mode"] == "cli"
    assert out["scores"]["policy_version"] == "built-in"
    assert len(out["scores"]["policy_checksum"]) == 64
    assert out["model_version"].startswith("cli:")
    assert out["status"] == "completed"


def test_policy_reports_opa_not_executed_when_missing(samples, tmp_path, monkeypatch):
    monkeypatch.setattr(pc.shutil, "which", lambda _: None)
    path, k = samples["image"]
    out = run(path, k, tmp_path)["policy_compliance"]
    assert out["scores"]["opa_executed"] is False
    assert "opa_evaluation" in out["capabilities_unavailable"]
    assert out["status"] == "unavailable"


# ---------- 7. adversarial robustness ----------

def test_adversarial_detector_output_stability_unavailable_without_detector(samples, tmp_path):
    path, k = samples["image"]
    out = run(path, k, tmp_path)["adversarial_robustness"]
    assert "fingerprint_stability" in out["capabilities_completed"]
    assert "detector_output_stability" in out["capabilities_unavailable"]
    assert out["scores"]["detector_output_stability"] is None
    assert out["status"] == "partial"


def test_adversarial_video_is_not_applicable(samples, tmp_path):
    path, k = samples["video"]
    assert run(path, k, tmp_path)["adversarial_robustness"]["status"] == "not_applicable"


# ---------- 8. generator detection ----------

def test_generator_names_media_specific_unavailable_capabilities(samples, tmp_path):
    for kind, cap in (("image", "image_ai_classifier"), ("video", "video_frame_ai_classifier")):
        path, k = samples[kind]
        out = run(path, k, tmp_path)["generator_detection"]
        assert cap in out["capabilities_unavailable"], kind
        assert out["scores"]["ai_likelihood"] is None
    path, k = samples["audio"]
    out = run(path, k, tmp_path)["generator_detection"]
    assert "audio_ai_classifier" in out["capabilities_unavailable"]


def test_generator_document_reports_unavailable_document_analysis_not_a_pass(samples, tmp_path):
    """V4: a document is never 'not applicable' to AI-content analysis. It is unavailable until a validated model runs."""
    path, k = samples["document"]
    out = run(path, k, tmp_path)["generator_detection"]
    assert out["status"] == "partial"
    assert "document_ai_content_analysis" in out["capabilities_unavailable"]
    assert out["scores"]["ai_likelihood"] is None


# ---------- mandatory policy decides the gate, not the module ----------

def test_optional_metadata_prnu_gap_does_not_flag_the_gate(samples, tmp_path):
    path, k = samples["image"]
    outputs = run(path, k, tmp_path, policy={"config": {**pc.load_config("india"), "require_ai_detection": False,
                                                          "mandatory_modules": ["metadata_forensics", "rights_radar", "identity_consent"]},
                                              "version": "test"})
    assert outputs["metadata_forensics"]["status"] == "partial"
    assert "prnu_camera_attribution" in outputs["metadata_forensics"]["capabilities_unavailable"]
    policy_ids = {f["code"] for f in outputs["policy_compliance"]["findings"]}
    assert "MODULE-001" not in policy_ids


@requires_opa
def test_mandatory_capability_gap_does_flag(tmp_path):
    """A policy that names PRNU as mandatory must flag when PRNU did not run."""
    facts = {"modules": {"metadata_forensics": "partial"},
             "capabilities_attempted": {"metadata_forensics": ["exif_checks", "prnu_camera_attribution"]},
             "capabilities_completed": {"metadata_forensics": ["exif_checks"]},
             "ai_likelihood": 0.1, "ai_tool_tag": False, "ai_disclosed": True, "rights_matches": [],
             "consents": [], "undeclared_identities": 0, "review_findings": []}
    config = {**pc.load_config("india"), "require_ai_detection": False, "mandatory_modules": ["metadata_forensics"],
              "mandatory_capabilities": {"metadata_forensics": ["prnu_camera_attribution"]}}
    result, _ = pc.evaluate({"region": "india", "config": config, "facts": facts})
    assert any(f["policy_id"] == "MODULE-001" for f in result["flags"])


@requires_opa
def test_mandatory_capability_completed_does_not_flag(tmp_path):
    from app.modules import capability_registry as reg
    modules = {"metadata_forensics": "partial"}
    attempted = {"metadata_forensics": ["exif_checks", "prnu_camera_attribution"]}
    completed = {"metadata_forensics": ["exif_checks", "prnu_camera_attribution"]}
    facts = {"media_kind": "image", "modules": modules, "capabilities_attempted": attempted,
             "capabilities_completed": completed, **reg.applicability_facts("image", modules, attempted, completed),
             "ai_likelihood": 0.1, "ai_tool_tag": False, "ai_disclosed": True, "rights_matches": [],
             "consents": [], "undeclared_identities": 0, "review_findings": []}
    config = {**pc.load_config("india"), "require_ai_detection": False, "mandatory_modules": ["metadata_forensics"],
              "mandatory_capabilities": {"metadata_forensics": ["prnu_camera_attribution"]}}
    result, _ = pc.evaluate({"region": "india", "config": config, "facts": facts})
    assert not any(f["policy_id"] == "MODULE-001" for f in result["flags"])


# ---------- settle() unit checks ----------

def test_settle_counts_unregistered_unavailable_capability_in_denominator():
    out = ModuleOutput(module="m", capabilities_completed=["a"], capabilities_unavailable=["b"]).settle()
    assert out.coverage == 0.5 and out.status == "partial"


def test_record_helper_registers_attempt_and_outcome():
    out = ModuleOutput(module="m")
    out.record("x", True)
    out.record("y", False, "limit")
    assert out.capabilities_attempted == ["x", "y"]
    assert out.capabilities_completed == ["x"] and out.capabilities_unavailable == ["y"]
    assert "limit" in out.limitations
