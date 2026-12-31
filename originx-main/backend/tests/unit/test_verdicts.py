"""Verdict and module-status tests. decide() is tested as a pure function; the end-to-end cases run the
real modules and the real OPA CLI, and skip (never pass) when the opa binary is not installed."""
import shutil
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from app.modules.policy_compliance import service as pc
from app.modules.base import ModuleInput, ModuleOutput
from app.modules.registry import PIPELINE
from app.services.analysis_service import EXPECTED_MODULES, decide
from tests.conftest import image_bytes

requires_opa = pytest.mark.skipif(shutil.which("opa") is None, reason="opa binary not installed")


def completed(name):
    return {"module": name, "status": "completed", "findings": [], "scores": {}, "capabilities_attempted": [],
            "capabilities_completed": [], "capabilities_unavailable": []}


def all_completed(policy_findings=None, policy_status="completed"):
    outputs = {name: completed(name) for name in EXPECTED_MODULES if name != "policy_compliance"}
    outputs["policy_compliance"] = {**completed("policy_compliance"), "status": policy_status,
                                    "findings": policy_findings or []}
    return outputs


def finding(pid, effect, action="Act"):
    return {"code": pid, "message": f"{pid} message", "severity": "high", "data": {"effect": effect, "action": action}}


# ---------- ModuleOutput status and coverage ----------

def test_settle_downgrades_completed_with_unavailable_capability():
    out = ModuleOutput(module="m", status="completed", capabilities_attempted=["a", "b"],
                       capabilities_completed=["a"], capabilities_unavailable=["b"]).settle()
    assert out.status == "partial" and out.coverage == 0.5


def test_settle_unavailable_when_nothing_completed():
    out = ModuleOutput(module="m", status="completed", capabilities_attempted=["a"],
                       capabilities_unavailable=["a"]).settle()
    assert out.status == "unavailable" and out.coverage == 0.0


def test_settle_full_coverage_stays_completed():
    out = ModuleOutput(module="m", capabilities_attempted=["a", "b"], capabilities_completed=["a", "b"]).settle()
    assert out.status == "completed" and out.coverage == 1.0


def test_settle_never_overrides_explicit_statuses():
    for status in ("failed", "demo", "not_applicable"):
        out = ModuleOutput(module="m", status=status, capabilities_attempted=["a"],
                           capabilities_unavailable=["a"]).settle()
        assert out.status == status


def test_settle_with_nothing_attempted_has_no_coverage():
    out = ModuleOutput(module="m").settle()
    assert out.status == "completed" and out.coverage is None


# ---------- decide(): verdict matrix ----------

def test_all_completed_and_no_findings_is_go():
    v = decide(all_completed())
    assert v["verdict"] == "GO" and v["missing_modules"] == []


def test_block_trigger_is_block_even_with_partial_modules():
    outputs = all_completed([finding("CONSENT-001", "block")])
    outputs["identity_consent"]["status"] = "partial"
    assert decide(outputs)["verdict"] == "BLOCK"


def test_block_wins_over_flag():
    outputs = all_completed([finding("RIGHTS-002", "flag"), finding("RIGHTS-001", "block")])
    assert decide(outputs)["verdict"] == "BLOCK"


def test_flag_trigger_is_flag():
    assert decide(all_completed([finding("AI-001", "flag")]))["verdict"] == "FLAG"


@pytest.mark.parametrize("status", ["unavailable", "failed", "partial", "demo"])
def test_policy_not_completed_is_flag_never_go(status):
    assert decide(all_completed(policy_status=status))["verdict"] == "FLAG"


def test_missing_policy_result_is_flag():
    outputs = all_completed()
    del outputs["policy_compliance"]
    assert decide(outputs)["verdict"] == "FLAG"


def test_missing_module_output_is_flag():
    outputs = all_completed()
    del outputs["rights_radar"]
    v = decide(outputs)
    assert v["verdict"] == "FLAG" and v["missing_modules"] == ["rights_radar"]


def test_failed_module_is_flag():
    outputs = all_completed()
    outputs["metadata_forensics"]["status"] = "failed"
    assert decide(outputs)["verdict"] == "FLAG"


def test_demo_output_cannot_produce_go():
    outputs = all_completed()
    outputs["generator_detection"]["status"] = "demo"
    v = decide(outputs)
    assert v["verdict"] == "FLAG" and "SYSTEM-DEMO" in v["policy_ids"]


def test_non_mandatory_partial_is_disclosed_not_counted_as_passed():
    outputs = all_completed()
    outputs["synthesis_localization"]["status"] = "partial"
    outputs["synthesis_localization"]["capabilities_unavailable"] = ["video_frames"]
    v = decide(outputs)
    assert v["verdict"] == "GO"
    assert "synthesis_localization" in v["not_assessed"]
    assert v["capability_gaps"] == {"synthesis_localization": ["video_frames"]}


def test_non_mandatory_unavailable_is_disclosed_and_not_go_success():
    outputs = all_completed()
    outputs["memorization_probe"]["status"] = "unavailable"
    v = decide(outputs)
    assert "memorization_probe" in v["not_assessed"]
    assert any("not assessed" in e for e in v["explanations"])


def test_review_flag_on_completed_policy_is_flag():
    assert decide(all_completed([finding("REVIEW-001", "flag")]))["verdict"] == "FLAG"


def test_verdict_is_not_an_average_of_scores():
    outputs = all_completed([finding("AI-001", "flag")])
    outputs["generator_detection"]["scores"] = {"ai_likelihood": 0.0}
    outputs["metadata_forensics"]["scores"] = {"contradictions": 0}
    assert decide(outputs)["verdict"] == "FLAG"


# ---------- real modules + real OPA CLI ----------

def run_pipeline(tmp_path, declared=None, consents=None, policy=None, vault=False):
    """Mirrors analysis_service.run_job: every module in order, feeding previous outputs forward.

    vault=True supplies a one-asset Rights Vault holding this exact image, so comparisons really run.
    """
    import hashlib
    from app.modules.rights_radar.fingerprint import fingerprint
    path = tmp_path / f"{uuid.uuid4()}.png"
    path.write_bytes(image_bytes(7))
    references = []
    if vault:
        references = [{"id": "ref-1", "title": "Reference", "owner": "Test owner", "licence_status": "licensed",
                       "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                       "fingerprint": fingerprint(str(path), "image")}]
    inp = ModuleInput(path=str(path), kind="image", filename="a.png", sha256="0" * 64, declared=declared or {},
                      consents=consents or [], policy=policy or {}, region="india", references=references)
    for name, run in PIPELINE:
        inp.previous[name] = run(inp).model_dump(mode="json")
    return inp.previous


def strict_policy(**overrides):
    return {"config": {**pc.load_config("india"), **overrides}, "version": "test"}


# An authorised AI-detection override must remove the module AND its capability requirement together. A
# mandatory_capabilities entry for a module that is no longer mandatory is rejected as an invalid policy.
# identity_consent names only consent_validation: the default whole-module requirement also covers identity_matching,
# which is not implemented, so a whole-module identity requirement cannot pass for visual or audio media.
NO_AI_OVERRIDE = {"require_ai_detection": False,
                  "mandatory_modules": ["metadata_forensics", "rights_radar", "identity_consent"],
                  "mandatory_capabilities": {"metadata_forensics": ["exif_checks", "timestamp_checks"],
                                             "rights_radar": ["exact_hash", "perceptual_hash"],
                                             "identity_consent": ["consent_validation"]}}


@requires_opa
def test_real_run_without_detector_is_flag_with_ai_gap(tmp_path):
    outputs = run_pipeline(tmp_path)
    gen = outputs["generator_detection"]
    assert gen["status"] == "partial" and gen["capabilities_unavailable"] == ["image_ai_classifier"]
    assert gen["scores"]["ai_likelihood"] is None
    v = decide(outputs)
    assert v["verdict"] == "FLAG" and {"AI-001", "MODULE-001"} <= set(v["policy_ids"])


@requires_opa
def test_go_only_when_authorised_policy_removes_ai_requirement(tmp_path):
    """The explicit, authorised override path: AI detection is not required and not mandatory."""
    policy = strict_policy(**NO_AI_OVERRIDE)
    outputs = run_pipeline(tmp_path, policy=policy, vault=True)
    v = decide(outputs)
    assert v["verdict"] == "GO", v
    assert "generator_detection" in v["not_assessed"]


@requires_opa
def test_revoked_consent_blocks_even_though_identity_module_is_partial(tmp_path):
    """Regression: partial modules must keep their scores, otherwise consent BLOCK rules silently stop."""
    now = datetime.now(timezone.utc)
    consent = {"id": "c1", "person_name": "Ada", "consent_type": "face", "scope": ["publication"],
               "valid_from": now - timedelta(days=1), "valid_until": now + timedelta(days=30),
               "revoked_at": now}
    policy = strict_policy(require_ai_detection=False)
    outputs = run_pipeline(tmp_path, declared={"consent_ids": ["c1"], "usage": "publication"},
                           consents=[consent], policy=policy)
    assert outputs["identity_consent"]["status"] == "partial"
    assert outputs["identity_consent"]["capabilities_unavailable"] == ["identity_matching"]
    assert decide(outputs)["verdict"] == "BLOCK"


@requires_opa
def test_missing_opa_never_permits_go(tmp_path, monkeypatch):
    monkeypatch.setattr(pc.shutil, "which", lambda _: None)
    policy = strict_policy(**NO_AI_OVERRIDE)
    outputs = run_pipeline(tmp_path, policy=policy)
    assert outputs["policy_compliance"]["status"] == "unavailable"
    assert decide(outputs)["verdict"] == "FLAG"


@requires_opa
def test_opa_evaluation_error_never_permits_go(tmp_path, monkeypatch):
    def broken(*_args, **_kwargs):
        raise RuntimeError("OPA evaluation failed")
    monkeypatch.setattr(pc, "evaluate", broken)
    outputs = run_pipeline(tmp_path)
    assert outputs["policy_compliance"]["status"] == "unavailable"
    assert decide(outputs)["verdict"] == "FLAG"
