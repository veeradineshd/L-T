"""Rego capability gate: fail-closed behaviour checked against the real OPA. Runs on the OPA CLI, and on an OPA
server when one can be started. Skips (never passes) when OPA is not installed."""
import copy
import shutil
import socket
import subprocess
import time
from pathlib import Path
import httpx
import pytest
from app.modules import capability_registry as reg
from app.modules.policy_compliance import service as pc

requires_opa = pytest.mark.skipif(shutil.which("opa") is None, reason="opa binary not installed")


def facts(media="image", statuses=None, attempted=None, completed=None, ai_likelihood=0.1):
    """Facts shaped like policy_compliance.build_facts, with every applicable capability completed unless told."""
    modules = {m: "completed" for m in reg.MODULES}
    modules.update(statuses or {})
    att = {m: list(reg.applicable(m, media)) for m in reg.MODULES}
    comp = {m: list(reg.applicable(m, media)) for m in reg.MODULES}
    att.update(attempted or {})
    comp.update(completed or {})
    return {"media_kind": media, "modules": modules, "capabilities_attempted": att, "capabilities_completed": comp,
            **reg.applicability_facts(media, modules, att, comp),
            "ai_likelihood": ai_likelihood, "ai_tool_tag": False, "ai_disclosed": True, "rights_matches": [],
            "consents": [], "undeclared_identities": 0, "review_findings": []}


def config(**overrides):
    return {**pc.load_config("india"), **overrides}


def evaluate(media="image", cfg=None, **kw):
    result, _run = pc.evaluate({"region": "india", "config": cfg or config(), "facts": facts(media, **kw)})
    return result


def ids(result, key="flags"):
    return {f["policy_id"] for f in result[key]}


@requires_opa
def test_all_applicable_capabilities_complete_produces_no_flags():
    result = evaluate("image", completed={"generator_detection": ["metadata_tags", "spectral_analysis",
                                                                  "image_ai_classifier"]})
    assert result["flags"] == [] and result["blocks"] == []


# ---------- the unattempted-capability bypass (regression) ----------

@requires_opa
def test_unattempted_applicable_mandatory_capability_is_unresolved():
    """V3 treated an unattempted capability as satisfied. It must now be FLAG."""
    result = evaluate("image", attempted={"metadata_forensics": ["content_consistency_checks"]},
                      completed={"metadata_forensics": ["content_consistency_checks"]})
    assert "MODULE-001" in ids(result)


@requires_opa
def test_unknown_mandatory_capability_bypassing_validation_is_unresolved():
    cfg = config(mandatory_capabilities={"metadata_forensics": ["made_up_capability"]})
    assert "MODULE-001" in ids(evaluate("image", cfg=cfg))


@requires_opa
def test_capability_of_another_module_does_not_satisfy_this_module():
    cfg = config(mandatory_capabilities={"metadata_forensics": ["exact_hash"]})
    assert "MODULE-001" in ids(evaluate("image", cfg=cfg))


@requires_opa
def test_completed_name_that_is_not_registered_for_the_module_does_not_pass():
    cfg = config(mandatory_capabilities={"metadata_forensics": ["fake_check"]},
                 mandatory_modules=["metadata_forensics"])
    result = evaluate("image", cfg=cfg, completed={"metadata_forensics": ["exif_checks", "fake_check"]})
    assert "MODULE-001" in ids(result)


@requires_opa
def test_missing_registry_fact_fails_closed():
    f = facts("image")
    del f["registry"]
    result, _ = pc.evaluate({"region": "india", "config": config(), "facts": f})
    assert "MODULE-001" in ids(result)


@requires_opa
def test_missing_applicability_fact_fails_closed_for_ai():
    f = facts("image")
    del f["applicable"]
    result, _ = pc.evaluate({"region": "india", "config": config(), "facts": f})
    assert "AI-001" in ids(result)


# ---------- module statuses ----------

@requires_opa
@pytest.mark.parametrize("status", ["partial", "unavailable", "failed", "demo"])
def test_mandatory_module_with_bad_status_is_flag(status):
    cfg = config(mandatory_capabilities={})  # whole-module requirement for all mandatory modules
    assert "MODULE-001" in ids(evaluate("image", cfg=cfg, statuses={"metadata_forensics": status}))


@requires_opa
def test_mandatory_module_with_unrecognised_status_is_flag():
    cfg = config(mandatory_capabilities={})
    assert "MODULE-001" in ids(evaluate("image", cfg=cfg, statuses={"rights_radar": "mostly_fine"}))


@requires_opa
def test_missing_module_output_is_flag():
    f = facts("image")
    del f["modules"]["rights_radar"]
    result, _ = pc.evaluate({"region": "india", "config": config(mandatory_capabilities={}), "facts": f})
    assert "MODULE-001" in ids(result)


@requires_opa
def test_named_capability_completed_but_module_failed_is_flag():
    result = evaluate("image", statuses={"metadata_forensics": "failed"})
    assert "MODULE-001" in ids(result)


@requires_opa
def test_optional_capability_gap_does_not_flag_when_mandatory_caps_pass():
    result = evaluate("image", statuses={"metadata_forensics": "partial"},
                      attempted={"metadata_forensics": ["exif_checks", "timestamp_checks", "prnu_camera_attribution"]},
                      completed={"metadata_forensics": ["exif_checks", "timestamp_checks"]})
    assert "MODULE-001" not in ids(result)


# ---------- AI detection per media kind ----------

@requires_opa
def test_image_ai_missing_flags_for_image():
    result = evaluate("image", completed={"generator_detection": ["metadata_tags", "spectral_analysis"]},
                      ai_likelihood=None)
    assert {"AI-001", "MODULE-001"} <= ids(result)


@requires_opa
def test_image_ai_does_not_satisfy_a_document():
    """A completed image classifier must not satisfy document AI-content analysis."""
    result = evaluate("document", completed={"generator_detection": ["metadata_tags", "image_ai_classifier"]},
                      ai_likelihood=None)
    assert "MODULE-001" in ids(result) and "AI-001" in ids(result)


@requires_opa
def test_image_ai_does_not_satisfy_audio_or_video():
    assert "AI-001" in ids(evaluate("audio", completed={"generator_detection": ["spectral_analysis",
                                                                               "image_ai_classifier"]}, ai_likelihood=None))
    assert "AI-001" in ids(evaluate("video", completed={"generator_detection": ["spectral_analysis",
                                                                               "image_ai_classifier"]}, ai_likelihood=None))


@requires_opa
def test_document_missing_ai_analysis_is_flag():
    result = evaluate("document", completed={"generator_detection": ["metadata_tags"]}, ai_likelihood=None)
    assert {"AI-001", "MODULE-001"} <= ids(result)


@requires_opa
def test_document_with_completed_document_analysis_has_no_ai_flag():
    result = evaluate("document", completed={"generator_detection": ["metadata_tags", "document_ai_content_analysis"]},
                      ai_likelihood=0.1)
    assert "AI-001" not in ids(result) and "MODULE-001" not in ids(result)


@requires_opa
def test_require_ai_detection_false_does_not_flag_ai_but_mandatory_caps_still_apply():
    cfg = config(require_ai_detection=False)
    result = evaluate("document", cfg=cfg, completed={"generator_detection": ["metadata_tags"]}, ai_likelihood=None)
    assert "AI-001" not in ids(result)
    assert "MODULE-001" in ids(result)  # the mandatory capability list still applies


# ---------- BLOCK keeps priority ----------

@requires_opa
def test_block_fires_alongside_flag_conditions():
    f = facts("image", statuses={"metadata_forensics": "failed"})
    f["rights_matches"] = [{"id": "r1", "similarity": 0.99, "strength": "strong", "licence": "unknown"}]
    result, _ = pc.evaluate({"region": "india", "config": config(), "facts": f})
    assert "RIGHTS-001" in ids(result, "blocks") and "MODULE-001" in ids(result)


@requires_opa
def test_revoked_consent_is_block():
    f = facts("image")
    f["consents"] = [{"id": "c1", "status": "revoked"}]
    result, _ = pc.evaluate({"region": "india", "config": config(), "facts": f})
    assert "CONSENT-001" in ids(result, "blocks")


# ---------- OPA CLI and OPA server give the same answer ----------

def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def opa_server():
    if shutil.which("opa") is None:
        pytest.skip("opa binary not installed")
    port = free_port()
    files = [str(f) for _rel, f in __import__("app.utils.policy_integrity", fromlist=["x"]).rego_files("policies")]
    proc = subprocess.Popen(["opa", "run", "--server", "--addr", f"127.0.0.1:{port}", *files],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}"
    for _ in range(50):
        try:
            if httpx.get(f"{url}/health", timeout=1).status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.1)
    else:
        proc.kill()
        pytest.skip("opa server did not start")
    yield url
    proc.kill()


@requires_opa
def test_cli_and_server_agree_on_the_same_gate(opa_server, monkeypatch):
    cfg = config(mandatory_capabilities={"metadata_forensics": ["exif_checks", "prnu_camera_attribution"]})
    doc = {"region": "india", "config": cfg, "facts": facts("image", statuses={"metadata_forensics": "partial"},
                                                           attempted={"metadata_forensics": ["exif_checks",
                                                                                             "prnu_camera_attribution"]},
                                                           completed={"metadata_forensics": ["exif_checks"]})}
    cli, cli_run = pc.evaluate(copy.deepcopy(doc))
    fake = type("S", (), {"opa_url": opa_server, "opa_binary": "opa", "policy_dir": "policies"})()
    monkeypatch.setattr(pc, "get_settings", lambda: fake)
    server, server_run = pc.evaluate(copy.deepcopy(doc))
    assert cli_run["mode"] == "cli" and server_run["mode"] == "server"
    assert ids(cli) == ids(server) and "MODULE-001" in ids(cli)


@requires_opa
def test_opa_rego_syntax_is_valid_for_all_policy_files():
    files = [str(f) for _rel, f in __import__("app.utils.policy_integrity", fromlist=["x"]).rego_files("policies")]
    assert files, "no Rego files found"
    subprocess.run(["opa", "check", *files], check=True, capture_output=True)
