"""V4 module behaviour: document AI analysis, identity limits, policy integrity hashes and tamper detection."""
import shutil
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import hashlib

import pytest
import soundfile as sf
from reportlab.pdfgen.canvas import Canvas
from app.modules import capability_registry as reg
from app.modules.base import ModuleInput
from app.modules.generator_detection import document_adapter, service as gen
from app.modules.identity_consent import service as ident
from app.modules.policy_compliance import service as pc
from app.modules.registry import PIPELINE
from app.services import evidence_service
from app.services.analysis_service import decide, policy_integrity
from app.utils.hashing import sha256_json
from app.utils.policy_integrity import policy_config_checksum, rego_bundle_checksum, rego_files
from tests.conftest import image_bytes
from tests.unit.test_capabilities import run

requires_opa = pytest.mark.skipif(shutil.which("opa") is None, reason="opa binary not installed")


def settings(**kw):
    base = dict(generator_model_path="", demo_mode=False, document_adapter="", document_model_path="")
    base.update(kw)
    return SimpleNamespace(**base)


@pytest.fixture
def pdf(tmp_path):
    path = tmp_path / "doc.pdf"
    c = Canvas(str(path))
    c.drawString(50, 700, "This is an ordinary paragraph written by a person.")
    c.save()
    return path


@pytest.fixture
def pdf_with_ai_words(tmp_path):
    path = tmp_path / "ai.pdf"
    c = Canvas(str(path))
    c.drawString(50, 700, "As an AI language model, I generated this text.")
    c.save()
    return path


# ---------- document AI-content analysis ----------

def test_document_is_not_image_or_video_ai_checked(pdf, tmp_path):
    out = run(pdf, "document", tmp_path)["generator_detection"]
    attempted = set(out["capabilities_attempted"])
    assert "image_ai_classifier" not in attempted and "video_frame_ai_classifier" not in attempted
    assert "document_ai_content_analysis" in attempted


def test_document_without_a_validated_model_is_unavailable_not_passed(pdf, tmp_path, monkeypatch):
    monkeypatch.setattr(gen, "get_settings", lambda: settings())
    out = run(pdf, "document", tmp_path)["generator_detection"]
    assert "document_ai_content_analysis" in out["capabilities_unavailable"]
    assert out["scores"]["ai_likelihood"] is None
    assert out["status"] == "partial"


def test_ai_wording_in_the_text_does_not_count_as_detection(pdf_with_ai_words, tmp_path, monkeypatch):
    """Keyword matching is not AI-authorship analysis. Without a validated adapter the result stays unavailable."""
    monkeypatch.setattr(gen, "get_settings", lambda: settings())
    out = run(pdf_with_ai_words, "document", tmp_path)["generator_detection"]
    assert "document_ai_content_analysis" in out["capabilities_unavailable"]
    assert "document_ai_content_analysis" not in out["capabilities_completed"]


def test_a_configured_path_without_a_registered_adapter_does_nothing(pdf, tmp_path, monkeypatch):
    model = tmp_path / "model.bin"
    model.write_bytes(b"not a real model")
    monkeypatch.setattr(gen, "get_settings", lambda: settings(document_adapter="unregistered",
                                                             document_model_path=str(model)))
    out = run(pdf, "document", tmp_path)["generator_detection"]
    assert "document_ai_content_analysis" in out["capabilities_unavailable"]


FIXTURE_REPORT = b"fixture validation report (test only, not a measured result)"
FIXTURE_REPORT_SHA = hashlib.sha256(FIXTURE_REPORT).hexdigest()


def write_model_and_report(directory):
    """A model file and the validation report that its metadata points to, side by side."""
    model = directory / "model.bin"
    model.write_bytes(b"fixture")
    (directory / "validation_report.json").write_bytes(FIXTURE_REPORT)
    return model


def valid_metadata(calibrated=True):
    """Complete metadata for a test-only adapter. Values are fixture values, not measured results."""
    return {"model_name": "test-doc-adapter", "model_version": "1.0", "model_source": "test fixture",
            "model_licence": "test-only", "supported_formats": ["pdf"],
            "input_spec": {"format": "utf-8 text", "max_chars": document_adapter.MAX_CHARS},
            "output_spec": {"fields": ["ai_probability", "uncertainty", "calibrated"]},
            "training_data": "synthetic test fixture",
            "validation_data": {"description": "synthetic test fixture", "n_samples": 10,
                                "report_id": "fixture-report"},
            "validation_report": {"id": "fixture-report", "file": "validation_report.json",
                                  "sha256": FIXTURE_REPORT_SHA},
            "calibration": {"method": "fixture", "report_id": "fixture-report", "validated": calibrated},
            "evaluation_metrics": {"accuracy": 0.5}, "known_limitations": ["test fixture only"],
            "validation_status": "validated"}


class FakeDocumentAdapter(document_adapter.DocumentAIAdapter):
    name, version = "test-doc-adapter", "1.0"
    validation = {"dataset": "synthetic test fixture", "note": "test only"}
    metadata = valid_metadata(calibrated=True)

    def predict(self, text):
        assert len(text) <= document_adapter.MAX_CHARS
        return {"ai_probability": 0.2, "uncertainty": 0.1, "calibrated": True}


class UncalibratedDocumentAdapter(FakeDocumentAdapter):
    metadata = valid_metadata(calibrated=False)

    def predict(self, text):
        return {"ai_probability": 0.2, "uncertainty": 0.1, "calibrated": False}


def test_a_registered_validated_adapter_completes_the_capability(pdf, tmp_path, monkeypatch):
    model = write_model_and_report(tmp_path)
    monkeypatch.setitem(document_adapter.REGISTERED, "test-doc-adapter", FakeDocumentAdapter)
    monkeypatch.setattr(gen, "get_settings", lambda: settings(document_adapter="test-doc-adapter",
                                                             document_model_path=str(model)))
    out = run(pdf, "document", tmp_path)["generator_detection"]
    assert "document_ai_content_analysis" in out["capabilities_completed"]
    assert out["scores"]["ai_likelihood"] == 0.2 and out["model_name"] == "test-doc-adapter"


def test_unsupported_document_type_is_unavailable_not_guessed(tmp_path):
    docx = tmp_path / "a.docx"
    docx.write_bytes(b"not parsed")
    assert document_adapter.extract_text(str(docx)) is None


def test_corrupt_pdf_is_an_extraction_failure_not_a_pass(tmp_path):
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"%PDF-broken")
    assert document_adapter.extract_text(str(bad)) is None


def test_document_flags_the_gate_by_default(pdf, tmp_path, monkeypatch):
    monkeypatch.setattr(gen, "get_settings", lambda: settings())
    outputs = run(pdf, "document", tmp_path)
    v = decide(outputs)
    assert v["verdict"] == "FLAG"
    assert {"AI-001", "MODULE-001"} <= set(v["policy_ids"])


def test_documents_without_ai_requirement_still_disclose_the_gap(pdf, tmp_path, monkeypatch):
    monkeypatch.setattr(gen, "get_settings", lambda: settings())
    outputs = run(pdf, "document", tmp_path, policy={"config": {**pc.load_config("india"), "require_ai_detection": False,
                                                                  "mandatory_modules": ["metadata_forensics", "rights_radar", "identity_consent"],
                                                                  "mandatory_capabilities": {"metadata_forensics": ["exif_checks", "timestamp_checks"],
                                                                                              "rights_radar": ["exact_hash", "perceptual_hash"]}},
                                                      "version": "test"})
    assert "generator_detection" in decide(outputs)["not_assessed"]
    assert "document_ai_content_analysis" in decide(outputs)["capability_gaps"]["generator_detection"]


# ---------- identity limits ----------

def test_face_counting_does_not_satisfy_identity_matching(tmp_path, monkeypatch):
    path = tmp_path / "faces.png"
    path.write_bytes(image_bytes(4))
    monkeypatch.setattr(ident, "count_faces", lambda rgb: 2)
    out = run(path, "image", tmp_path)["identity_consent"]
    assert "face_detection" in out["capabilities_completed"]
    assert "identity_matching" in out["capabilities_unavailable"]
    assert "identity_matching" not in out["capabilities_completed"]
    assert out["status"] == "partial"


def test_voice_activity_does_not_satisfy_speaker_matching(tmp_path, monkeypatch):
    path = tmp_path / "voice.wav"
    sf.write(path, np.sin(np.linspace(0, 3000, 48000)) * 0.4, 16000)
    monkeypatch.setattr(ident, "voice_seconds", lambda y, sr: 5.0)
    out = run(path, "audio", tmp_path)["identity_consent"]
    assert "voice_activity_detection" in out["capabilities_completed"]
    assert "identity_matching" in out["capabilities_unavailable"]


def test_unresolved_identity_matching_is_flag_when_identity_is_present(tmp_path, monkeypatch):
    path = tmp_path / "faces.png"
    path.write_bytes(image_bytes(4))
    monkeypatch.setattr(ident, "count_faces", lambda rgb: 1)
    monkeypatch.setattr(gen, "get_settings", lambda: settings())
    outputs = run(path, "image", tmp_path)
    v = decide(outputs)
    assert v["verdict"] == "FLAG"
    assert "Mandatory check did not complete: identity_consent" in [t["message"] for t in v["triggers"]]


def test_no_identity_present_does_not_require_identity_matching(tmp_path, monkeypatch):
    path = tmp_path / "plain.png"
    path.write_bytes(image_bytes(5))
    monkeypatch.setattr(ident, "count_faces", lambda rgb: 0)
    out = run(path, "image", tmp_path)["identity_consent"]
    assert out["status"] == "completed"
    assert "identity_matching" not in out["capabilities_attempted"]


# ---------- policy integrity hashes ----------

def test_same_configuration_gives_the_same_checksum_regardless_of_key_order():
    a = {"block_similarity": 0.9, "mandatory_modules": ["x", "y"], "require_consent": True}
    b = {"require_consent": True, "mandatory_modules": ["x", "y"], "block_similarity": 0.9}
    assert policy_config_checksum(a) == policy_config_checksum(b)


def test_null_is_stable_and_distinct_from_absent():
    assert policy_config_checksum({"k": None}) == policy_config_checksum({"k": None})
    assert policy_config_checksum({"k": None}) != policy_config_checksum({})


def test_changing_a_policy_parameter_changes_the_configuration_checksum():
    base = pc.load_config("india")
    assert policy_config_checksum(base) != policy_config_checksum({**base, "block_similarity": 0.91})


def test_changing_a_rego_file_changes_the_bundle_checksum(tmp_path):
    src = Path("policies")
    dst = tmp_path / "policies"
    shutil.copytree(src, dst)
    before, info = rego_bundle_checksum(dst)
    assert before and info["files"] >= 4
    target = dst / "organisation" / "base.rego"
    target.write_text(target.read_text() + "\n# a comment changes the bytes\n")
    after, _ = rego_bundle_checksum(dst)
    assert before != after


def test_rego_bundle_uses_deterministic_relative_paths():
    rels = [rel for rel, _ in rego_files("policies")]
    assert rels == sorted(rels, key=lambda r: (["india", "eu", "us", "organisation"].index(r.split("/")[0]), r))
    assert all("/" in r and not r.startswith("/") and "\\" not in r for r in rels)


def test_missing_policy_directory_discloses_instead_of_guessing(tmp_path):
    checksum, info = rego_bundle_checksum(tmp_path / "nope")
    assert checksum is None and "error" in info


def test_policy_integrity_reports_incomplete_when_opa_did_not_run():
    summary = policy_integrity({"status": "unavailable", "scores": {"opa_executed": False,
                                                                     "policy_config_checksum": "abc",
                                                                     "rego_bundle_checksum": "def"}})
    assert summary["integrity_complete"] is False and summary["opa_executed"] is False


def test_signed_evidence_contains_both_checksums_and_tampering_is_detected():
    bundle = {"analysis_id": "a1", "policy_integrity": {"policy_config_checksum": "c" * 64,
                                                        "rego_bundle_checksum": "r" * 64,
                                                        "opa_executed": True},
              "decision": {"verdict": "FLAG"}}
    digest, signature, public_key = evidence_service.sign(bundle)
    assert evidence_service.verify(bundle, digest, signature, public_key)["signature_valid"]
    tampered = {**bundle, "policy_integrity": {**bundle["policy_integrity"], "rego_bundle_checksum": "x" * 64}}
    result = evidence_service.verify(tampered, digest, signature, public_key)
    assert not result["signature_valid"] and not result["digest_matches"]
    downgraded = {**bundle, "decision": {"verdict": "GO"}}
    assert not evidence_service.verify(downgraded, digest, signature, public_key)["signature_valid"]


def test_registry_and_pipeline_have_consistent_module_names():
    assert set(reg.MODULES) == {name for name, _ in PIPELINE}
