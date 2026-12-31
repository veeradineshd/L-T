"""V5 security regression suite: missing applicability, policy-integrity reporting, adapter validation and
publication separation. Rego cases run on the OPA CLI and, when available, on an OPA server. Nothing here passes
merely because another rule raised an unrelated flag: MODULE-001 is asserted with its module and capability."""
import copy
import hashlib
from pathlib import Path
import math
import shutil
import socket
import subprocess
import time
from types import SimpleNamespace
import httpx
import pytest
from app.modules import capability_registry as reg
from app.modules import capability_registry as registry
from app.modules.generator_detection import document_adapter as da
from app.modules.policy_compliance import service as pc
from app.services import evidence_service
from app.services.analysis_service import policy_integrity
from app.services.publication import publication_state
from app.utils import policy_integrity as integrity
from tests.unit.test_rego_gate import config, facts

requires_opa = pytest.mark.skipif(shutil.which("opa") is None, reason="opa binary not installed")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def opa_server_url():
    if shutil.which("opa") is None:
        pytest.skip("opa binary not installed")
    port = free_port()
    files = [str(f) for _rel, f in integrity.rego_files("policies")]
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


@pytest.fixture(params=["cli", "server"])
def opa_mode(request, monkeypatch):
    """Run the test against the OPA CLI, and against an OPA server when available."""
    if request.param == "cli":
        monkeypatch.setattr(pc, "get_settings", lambda: SimpleNamespace(opa_url="", opa_binary="opa",
                                                                        policy_dir="policies"))
    else:
        url = request.getfixturevalue("opa_server_url")
        monkeypatch.setattr(pc, "get_settings", lambda: SimpleNamespace(opa_url=url, opa_binary="opa",
                                                                        policy_dir="policies"))
    return request.param


def run(f, cfg=None):
    result, _run = pc.evaluate({"region": "india", "config": cfg or config(), "facts": f})
    return result


def module_flags(result, module):
    return [f for f in result["flags"] if f["policy_id"] == "MODULE-001" and f.get("module") == module]


def mandatory_gd(**overrides):
    """Config where generator detection is mandatory, AI detection is not separately required, and the classifiers
    are the mandatory capabilities."""
    base = {"require_ai_detection": False,
            "mandatory_capabilities": {"generator_detection": ["image_ai_classifier"]}}
    return config(**{**base, **overrides})


# ---------- 1. Missing applicability can never satisfy a mandatory check ----------

@requires_opa
def test_missing_applicability_for_a_mandatory_capability_is_flag(opa_mode):
    """The V4 bypass: the module's applicability and state entries are missing, and AI detection is off."""
    f = facts("image", completed={"generator_detection": ["metadata_tags", "spectral_analysis", "image_ai_classifier"]})
    del f["applicable"]["generator_detection"]
    del f["capability_states"]["generator_detection"]
    result = run(f, mandatory_gd())
    assert module_flags(result, "generator_detection"), result["flags"]
    assert module_flags(result, "generator_detection")[0]["unresolved_capabilities"] == ["image_ai_classifier"]


@requires_opa
def test_missing_applicability_map_is_unresolved(opa_mode):
    f = facts("image")
    del f["applicable"]
    assert module_flags(run(f), "metadata_forensics")


@requires_opa
def test_empty_applicability_map_is_unresolved(opa_mode):
    f = facts("image")
    f["applicable"] = {}
    assert module_flags(run(f), "metadata_forensics")


@requires_opa
def test_missing_module_applicability_is_unresolved(opa_mode):
    f = facts("image")
    del f["applicable"]["generator_detection"]
    assert module_flags(run(f, mandatory_gd()), "generator_detection")


@requires_opa
def test_missing_capability_applicability_is_unresolved(opa_mode):
    f = facts("image")
    del f["capability_states"]["generator_detection"]["image_ai_classifier"]
    assert module_flags(run(f, mandatory_gd()), "generator_detection")


@requires_opa
def test_incorrect_media_type_is_unresolved(opa_mode):
    """Applicability computed for a document while the evaluated media is an image."""
    f = facts("image", completed={"generator_detection": ["metadata_tags", "image_ai_classifier"]})
    f["applicability_media_kind"] = "document"
    assert module_flags(run(f, mandatory_gd()), "generator_detection")


@requires_opa
def test_registered_but_unattempted_capability_is_unresolved(opa_mode):
    f = facts("image", attempted={"metadata_forensics": ["content_consistency_checks"]},
              completed={"metadata_forensics": ["content_consistency_checks"]})
    flags = module_flags(run(f), "metadata_forensics")
    assert flags and "exif_checks" in flags[0]["unresolved_capabilities"]


@requires_opa
def test_unregistered_capability_is_unresolved(opa_mode):
    cfg = config(mandatory_capabilities={"metadata_forensics": ["made_up_check"]})
    flags = module_flags(run(facts("image"), cfg), "metadata_forensics")
    assert flags and flags[0]["unresolved_capabilities"] == ["made_up_check"]


@requires_opa
def test_cross_module_capability_does_not_satisfy_this_module(opa_mode):
    cfg = config(mandatory_capabilities={"metadata_forensics": ["exact_hash"]})
    flags = module_flags(run(facts("image"), cfg), "metadata_forensics")
    assert flags and flags[0]["unresolved_capabilities"] == ["exact_hash"]


@requires_opa
def test_explicit_registry_not_applicable_capability_is_accepted(opa_mode):
    """A capability the trusted registry marks not applicable to this media kind is the one legitimate exception."""
    cfg = mandatory_gd(mandatory_capabilities={"generator_detection": ["document_ai_content_analysis"]})
    assert module_flags(run(facts("image"), cfg), "generator_detection") == []


@requires_opa
def test_completed_mandatory_capability_is_accepted(opa_mode):
    cfg = config(mandatory_capabilities={"metadata_forensics": ["exif_checks", "timestamp_checks"]})
    assert module_flags(run(facts("image"), cfg), "metadata_forensics") == []


@requires_opa
def test_not_applicable_state_on_an_applicable_capability_is_inconsistent(opa_mode):
    """A capability the registry lists as applicable cannot be relabelled not_applicable by the input."""
    f = facts("image")
    f["capability_states"]["metadata_forensics"]["exif_checks"] = "not_applicable"
    assert module_flags(run(f), "metadata_forensics")


@requires_opa
def test_unknown_state_value_is_unresolved(opa_mode):
    f = facts("image")
    f["capability_states"]["metadata_forensics"]["exif_checks"] = "approved"
    assert module_flags(run(f), "metadata_forensics")


@requires_opa
def test_require_ai_detection_false_with_mandatory_module_missing_applicability(opa_mode):
    """The exact scenario from the V5 specification: AI detection not required, generator module mandatory,
    and its capability applicability information missing. Expected: FLAG with MODULE-001 for that module."""
    f = facts("image", completed={"generator_detection": ["metadata_tags", "spectral_analysis", "image_ai_classifier"]})
    del f["applicable"]["generator_detection"]
    f["capability_states"].pop("generator_detection")
    result = run(f, mandatory_gd(mandatory_modules=["generator_detection"]))
    assert [x["policy_id"] for x in result["flags"]] == ["MODULE-001"]
    assert result["flags"][0]["module"] == "generator_detection"


@requires_opa
def test_ai_gate_still_fails_closed_when_its_applicability_is_missing(opa_mode):
    f = facts("image")
    del f["applicable"]
    assert "AI-001" in {x["policy_id"] for x in run(f)["flags"]}


@requires_opa
def test_block_priority_is_kept_when_a_mandatory_check_is_unresolved(opa_mode):
    f = facts("image", statuses={"metadata_forensics": "failed"})
    f["rights_matches"] = [{"id": "r1", "similarity": 0.99, "strength": "strong", "licence": "unknown"}]
    result = run(f)
    assert any(b["policy_id"] == "RIGHTS-001" for b in result["blocks"])
    assert module_flags(result, "metadata_forensics")


def test_applicability_states_are_registry_derived_and_media_bound():
    modules = {m: "completed" for m in reg.MODULES}
    att = {m: list(reg.applicable(m, "document")) for m in reg.MODULES}
    states = reg.applicability_facts("document", modules, att, att)["capability_states"]["generator_detection"]
    assert states["image_ai_classifier"] == "not_applicable"
    assert states["document_ai_content_analysis"] == "applicable_and_completed"
    empty = reg.applicability_facts("document", {}, {}, {})["capability_states"]["generator_detection"]
    assert set(empty.values()) == {"applicability_unknown"}
    unknown_media = reg.applicability_facts("hologram", modules, att, att)["capability_states"]["generator_detection"]
    assert set(unknown_media.values()) == {"applicability_unknown"}


# ---------- 3. Integrity reporting ----------

def _document():
    return {"region": "india", "config": config(), "facts": facts("image")}


@requires_opa
def test_cli_integrity_matches_the_snapshot_that_opa_read(monkeypatch):
    monkeypatch.setattr(pc, "get_settings", lambda: SimpleNamespace(opa_url="", opa_binary="opa", policy_dir="policies"))
    _result, run_info = pc.evaluate(_document())
    assert run_info["mode"] == "cli" and run_info["rego_bundle_verified"] is True
    expected, _ = integrity.rego_bundle_checksum("policies")
    assert run_info["local_rego_bundle_checksum"] == expected
    assert run_info["remote_rego_bundle_checksum"] is None


def test_modified_snapshot_is_not_verified(tmp_path):
    checksum, _ = integrity.snapshot_rego_bundle("policies", tmp_path)
    assert integrity.verify_snapshot_unchanged(tmp_path, checksum) is True
    target = tmp_path / "organisation" / "base.rego"
    target.write_text(target.read_text() + "\n# changed\n")
    assert integrity.verify_snapshot_unchanged(tmp_path, checksum) is False


def test_snapshot_with_no_expected_checksum_is_not_verified(tmp_path):
    assert integrity.verify_snapshot_unchanged(tmp_path, None) is False


def _fake_policy_list(sources):
    class Resp:
        def raise_for_status(self):
            return None

        def json(self):
            return {"result": [{"id": str(i), "raw": raw} for i, raw in enumerate(sources)]}

    return lambda *_a, **_k: Resp()


def _local_raws():
    return [path.read_text() for _rel, path in integrity.rego_files("policies")]


def test_server_inspection_unavailable_is_reported_not_verified(monkeypatch):
    def unreachable(*_a, **_k):
        raise httpx.ConnectError("no policy list")

    monkeypatch.setattr(integrity.httpx, "get", unreachable)
    result = integrity.inspect_remote_sources("http://opa.invalid", "policies")
    assert result["available"] is False and result["sources_match"] is False and result["remote_checksum"] is None


def test_server_sources_matching_local_files_are_evidence_not_verification(opa_server_url):
    result = integrity.inspect_remote_sources(opa_server_url, "policies")
    assert result["available"] is True and result["sources_match"] is True
    assert result["remote_checksum"] == integrity.sha256_json(integrity.local_source_hashes("policies"))


def test_server_mismatched_source_is_not_a_match(monkeypatch):
    raws = _local_raws()
    raws[0] = raws[0] + "\n# tampered on server\n"
    monkeypatch.setattr(integrity.httpx, "get", _fake_policy_list(raws))
    result = integrity.inspect_remote_sources("http://opa.invalid", "policies")
    assert result["available"] is True and result["sources_match"] is False


def test_server_missing_policy_identity_is_not_a_match(monkeypatch):
    monkeypatch.setattr(integrity.httpx, "get", _fake_policy_list([]))
    result = integrity.inspect_remote_sources("http://opa.invalid", "policies")
    assert result["sources_match"] is False and "no loaded policy sources" in result["reason"]


def test_server_malformed_policy_list_is_unavailable(monkeypatch):
    class Resp:
        def raise_for_status(self):
            return None

        def json(self):
            return {"unexpected": True}

    monkeypatch.setattr(integrity.httpx, "get", lambda *_a, **_k: Resp())
    result = integrity.inspect_remote_sources("http://opa.invalid", "policies")
    assert result["available"] is False and result["sources_match"] is False


def test_server_error_status_is_unavailable(monkeypatch):
    class Resp:
        def raise_for_status(self):
            raise httpx.HTTPStatusError("500", request=None, response=None)

        def json(self):
            return {}

    monkeypatch.setattr(integrity.httpx, "get", lambda *_a, **_k: Resp())
    assert integrity.inspect_remote_sources("http://opa.invalid", "policies")["available"] is False


def _server_settings(url):
    return SimpleNamespace(opa_url=url, opa_binary="opa", policy_dir="policies")


@requires_opa
def test_server_evaluation_is_never_reported_as_verified(opa_server_url, monkeypatch):
    monkeypatch.setattr(pc, "get_settings", lambda: _server_settings(opa_server_url))
    _result, info = pc.evaluate(_document())
    assert info["mode"] == "server" and info["rego_bundle_verified"] is False
    assert info["remote_sources_stable"] is True


@requires_opa
def test_server_policy_changed_between_before_and_after_is_not_stable(opa_server_url, monkeypatch):
    """A policy reload during evaluation: the sources differ before and after, so the evaluation is not stable."""
    calls = {"n": 0}
    raws = _local_raws()
    changed = raws[:-1] + [raws[-1] + "\n# reloaded\n"]

    def get_changing(*_a, **_k):
        calls["n"] += 1
        return _fake_policy_list(raws if calls["n"] == 1 else changed)()

    class Post:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {"result": {"blocks": [], "flags": []}}

    monkeypatch.setattr(integrity.httpx, "get", get_changing)
    monkeypatch.setattr(pc.httpx, "post", lambda *_a, **_k: Post())
    monkeypatch.setattr(pc, "get_settings", lambda: _server_settings(opa_server_url))
    _result, info = pc.evaluate(_document())
    assert info["remote_sources_stable"] is False and info["rego_bundle_verified"] is False
    assert "changed" in info["rego_bundle_note"]


@requires_opa
def test_server_evaluation_error_raises_unavailable(opa_server_url, monkeypatch):
    class Boom:
        def raise_for_status(self):
            raise httpx.HTTPStatusError("500", request=None, response=None)

    monkeypatch.setattr(pc.httpx, "post", lambda *_a, **_k: Boom())
    monkeypatch.setattr(pc, "get_settings", lambda: _server_settings(opa_server_url))
    with pytest.raises(RuntimeError):
        pc.evaluate(_document())


@requires_opa
def test_server_mode_unverified_produces_flag_not_go(monkeypatch):
    """Through analyse(): an unverifiable server-mode policy must add a review finding, so the verdict is never GO."""
    from app.modules.base import ModuleInput
    from app.services.analysis_service import decide
    monkeypatch.setattr(pc.httpx, "get", _fake_policy_list([]))  # inspection finds no loaded sources
    monkeypatch.setattr(pc, "get_settings", lambda: _server_settings("http://opa.invalid"))

    class Post:
        def raise_for_status(self):
            return None

        def json(self):
            return {"result": {"blocks": [], "flags": []}}

    monkeypatch.setattr(pc.httpx, "post", lambda *_a, **_k: Post())
    inp = ModuleInput(path="x", kind="image", filename="a.png", sha256="0" * 64, previous={})
    out = pc.analyse(inp)
    assert any(f.code == "POLICY-INT-001" for f in out.findings)
    outputs = {"policy_compliance": out.model_dump(mode="json")}
    assert decide(outputs, expected=("policy_compliance",))["verdict"] == "FLAG"


@requires_opa
def test_cli_snapshot_changed_during_evaluation_is_not_verified(monkeypatch):
    """The OPA CLI reads a private snapshot. If that snapshot is modified while OPA runs, it is not verified."""
    import subprocess as sp
    real_run = sp.run

    def tampering_run(cmd, *a, **k):
        if "eval" in cmd:
            target = next(c for c in cmd if str(c).endswith(".rego"))
            with open(target, "a") as fh:
                fh.write("\n# modified during evaluation\n")
        return real_run(cmd, *a, **k)

    monkeypatch.setattr(pc, "get_settings", lambda: SimpleNamespace(opa_url="", opa_binary="opa", policy_dir="policies"))
    monkeypatch.setattr(pc.subprocess, "run", tampering_run)
    _result, info = pc.evaluate(_document())
    assert info["mode"] == "cli" and info["rego_bundle_verified"] is False


def test_policy_integrity_summary_does_not_claim_unverified_server_bundles():
    output = {"scores": {"policy_config_checksum": "a" * 64, "local_rego_bundle_checksum": "b" * 64,
                         "remote_rego_bundle_checksum": None, "rego_bundle_verified": False,
                         "rego_bundle_verified_on_server": False, "policy_integrity_complete": True,
                         "opa_executed": True, "opa_mode": "server"}}
    summary = policy_integrity(output)
    assert summary["rego_bundle_verified"] is False
    assert summary["integrity_complete"] is False
    assert summary["local_rego_bundle_checksum"] == "b" * 64 and summary["remote_rego_bundle_checksum"] is None


def test_tampering_with_integrity_fields_invalidates_the_signature():
    integrity_fields = policy_integrity({"scores": {"policy_config_checksum": "c" * 64,
                                                    "local_rego_bundle_checksum": "d" * 64,
                                                    "rego_bundle_verified": True, "opa_executed": True,
                                                    "policy_integrity_complete": True, "opa_mode": "cli"}})
    bundle = {"analysis_id": "x", "policy_integrity": integrity_fields}
    digest, signature, public_key = evidence_service.sign(bundle)
    assert evidence_service.verify(bundle, digest, signature, public_key)["signature_valid"] is True
    tampered = {**bundle, "policy_integrity": {**integrity_fields, "rego_bundle_verified": False}}
    outcome = evidence_service.verify(tampered, digest, signature, public_key)
    assert outcome["digest_matches"] is False and outcome["signature_valid"] is False


def test_invalid_stored_policy_is_flag_not_a_pass():
    from app.modules.base import ModuleInput
    bad = {"config": config(mandatory_capabilities={"metadata_forensics": ["made_up_check"]}), "version": "1"}
    inp = ModuleInput(path="x", kind="image", filename="a.png", sha256="0" * 64, policy=bad, previous={})
    out = pc.analyse(inp)
    assert out.status == "failed"
    assert any(f.code == "POLICY-INVALID" for f in out.findings)
    assert out.scores["opa_executed"] is False


# ---------- 4. Document adapter validation (V6: typed metadata and checksummed validation evidence) ----------

ADAPTER_REPORT = b"fixture validation report (test only, not a measured result)"
ADAPTER_REPORT_SHA = hashlib.sha256(ADAPTER_REPORT).hexdigest()


def _metadata(**changes):
    meta = {"model_name": "fixture-adapter", "model_version": "1.0", "model_source": "test fixture",
            "model_licence": "test-only", "supported_formats": ["pdf"],
            "input_spec": {"format": "utf-8 text", "max_chars": da.MAX_CHARS},
            "output_spec": {"fields": ["ai_probability", "uncertainty", "calibrated"]},
            "training_data": "fixture",
            "validation_data": {"description": "fixture", "n_samples": 10, "report_id": "rep-1"},
            "validation_report": {"id": "rep-1", "file": "validation_report.json", "sha256": ADAPTER_REPORT_SHA},
            "calibration": {"method": "fixture", "report_id": "rep-1", "validated": True},
            "evaluation_metrics": {"accuracy": 0.5}, "known_limitations": ["fixture"],
            "validation_status": "validated"}
    meta.update(changes)
    return meta


def _adapter(metadata=None, output=None, init_error=None, predict_error=None):
    class Adapter(da.DocumentAIAdapter):
        name, version = "fixture-adapter", "1.0"
        validation = {}
        metadata = None

        def __init__(self, model_path):
            if init_error:
                raise init_error
            super().__init__(model_path)

        def predict(self, text):
            if predict_error:
                raise predict_error
            return output if output is not None else {"ai_probability": 0.3, "uncertainty": 0.1, "calibrated": True}

    Adapter.metadata = metadata if metadata is not None else _metadata()
    return Adapter


@pytest.fixture
def model_file(tmp_path):
    """A model file with its validation report beside it, as registration requires."""
    path = tmp_path / "model.bin"
    path.write_bytes(b"fixture")
    (tmp_path / "validation_report.json").write_bytes(ADAPTER_REPORT)
    return str(path)


def _pdf_with_text(tmp_path):
    from reportlab.pdfgen.canvas import Canvas
    pdf = tmp_path / "doc.pdf"
    c = Canvas(str(pdf))
    c.drawString(50, 700, "An ordinary paragraph.")
    c.save()
    return pdf


def test_valid_adapter_metadata_registers(model_file, monkeypatch):
    monkeypatch.setitem(da.REGISTERED, "fixture", _adapter())
    assert da.validate_adapter_class(da.REGISTERED["fixture"]) == []
    adapter, reason = da.resolve_document_adapter("fixture", model_file)
    assert adapter is not None and reason is None


def test_missing_model_file_is_unavailable(tmp_path, monkeypatch):
    monkeypatch.setitem(da.REGISTERED, "fixture", _adapter())
    adapter, reason = da.resolve_document_adapter("fixture", str(tmp_path / "absent.bin"))
    assert adapter is None and "not present" in reason


def test_unregistered_adapter_is_unavailable(model_file):
    adapter, reason = da.resolve_document_adapter("nothing-registered", model_file)
    assert adapter is None and "not registered" in reason


def test_missing_validation_report_is_unavailable(tmp_path, monkeypatch):
    model = tmp_path / "model.bin"
    model.write_bytes(b"fixture")
    monkeypatch.setitem(da.REGISTERED, "fixture", _adapter())
    adapter, reason = da.resolve_document_adapter("fixture", str(model))
    assert adapter is None and "not present beside the model" in reason


def test_validation_report_with_wrong_checksum_is_rejected(model_file, monkeypatch):
    tampered = Path(model_file).parent / "validation_report.json"
    tampered.write_bytes(b"edited after the checksum was recorded")
    monkeypatch.setitem(da.REGISTERED, "fixture", _adapter())
    adapter, reason = da.resolve_document_adapter("fixture", model_file)
    assert adapter is None and "checksum does not match" in reason


def test_validation_report_path_traversal_is_rejected(model_file, monkeypatch):
    bad = _metadata(validation_report={"id": "rep-1", "file": "../validation_report.json",
                                       "sha256": ADAPTER_REPORT_SHA})
    monkeypatch.setitem(da.REGISTERED, "fixture", _adapter(metadata=bad))
    adapter, reason = da.resolve_document_adapter("fixture", model_file)
    assert adapter is None and reason


@pytest.mark.parametrize("changes", [
    {"validation_status": "pending"},
    {"model_licence": "unknown"},
    {"model_licence": ""},
    {"calibration": {"method": "fixture", "report_id": "rep-1", "validated": False}},
    {"calibration": {"method": "fixture", "validated": True}},
    {"calibration": {"method": "fixture", "report_id": "other", "validated": True}},
    {"evaluation_metrics": {"accuracy": 1.7}},
    {"evaluation_metrics": {"accuracy": True}},
    {"evaluation_metrics": {"vibes": 0.5}},
    {"evaluation_metrics": {}},
    {"supported_formats": ["docx"]},
    {"supported_formats": "pdf"},
    {"output_spec": {"fields": ["ai_probability"]}},
    {"known_limitations": "not a list"},
    {"known_limitations": []},
    {"validation_data": {"description": "x", "n_samples": 0, "report_id": "rep-1"}},
    {"validation_data": {"description": "x", "n_samples": True, "report_id": "rep-1"}},
    {"model_name": "someone-else"},
    {"training_data": ""},
    {"input_spec": []},
    {"validation_report": {"id": "rep-1", "file": "validation_report.json", "sha256": "short"}},
])
def test_invalid_metadata_is_rejected(changes, model_file, monkeypatch):
    monkeypatch.setitem(da.REGISTERED, "fixture", _adapter(metadata=_metadata(**changes)))
    adapter, reason = da.resolve_document_adapter("fixture", model_file)
    assert adapter is None and "registration checks" in reason


def test_missing_metadata_key_is_rejected(model_file, monkeypatch):
    meta = _metadata()
    del meta["calibration"]
    monkeypatch.setitem(da.REGISTERED, "fixture", _adapter(metadata=meta))
    adapter, reason = da.resolve_document_adapter("fixture", model_file)
    assert adapter is None and "calibration" in reason


def test_missing_metadata_block_is_rejected(model_file, monkeypatch):
    cls = _adapter()
    cls.metadata = None
    monkeypatch.setitem(da.REGISTERED, "fixture", cls)
    assert da.resolve_document_adapter("fixture", model_file)[0] is None


def test_model_loading_failure_is_unavailable(model_file, monkeypatch):
    monkeypatch.setitem(da.REGISTERED, "fixture", _adapter(init_error=OSError("corrupt weights")))
    adapter, reason = da.resolve_document_adapter("fixture", model_file)
    assert adapter is None and "could not be loaded" in reason


@pytest.mark.parametrize("output", [
    {"ai_probability": float("nan"), "uncertainty": 0.1, "calibrated": True},
    {"ai_probability": float("inf"), "uncertainty": 0.1, "calibrated": True},
    {"ai_probability": 1.5, "uncertainty": 0.1, "calibrated": True},
    {"ai_probability": -0.1, "uncertainty": 0.1, "calibrated": True},
    {"ai_probability": True, "uncertainty": 0.1, "calibrated": True},
    {"ai_probability": "0.2", "uncertainty": 0.1, "calibrated": True},
    {"ai_probability": 0.2, "uncertainty": float("nan"), "calibrated": True},
    {"ai_probability": 0.2, "uncertainty": 2.0, "calibrated": True},
    {"ai_probability": 0.2, "calibrated": True},                       # uncertainty key missing
    {"ai_probability": 0.2, "uncertainty": None},                      # calibrated missing
    {"ai_probability": 0.2, "uncertainty": 0.1, "calibrated": "yes"},
    {"ai_probability": 0.2, "uncertainty": 0.1, "calibrated": True, "label": "unsure"},
    {"ai_probability": 0.2, "uncertainty": 0.1, "calibrated": True, "model_name": "other"},
    "not a mapping",
])
def test_invalid_output_is_rejected(output):
    adapter = _adapter()(".")
    assert da.validate_output(output, adapter)


def test_uncertainty_may_be_explicitly_none():
    adapter = _adapter()(".")
    assert da.validate_output({"ai_probability": 0.2, "uncertainty": None, "calibrated": True}, adapter) == []


def _run_document(tmp_path, monkeypatch, adapter_cls, model_file):
    from app.modules.generator_detection import service as gen
    from app.modules.base import ModuleInput
    from tests.unit.test_v4_modules import settings
    pdf = _pdf_with_text(tmp_path)
    monkeypatch.setitem(da.REGISTERED, "fixture", adapter_cls)
    monkeypatch.setattr(gen, "get_settings", lambda: settings(document_adapter="fixture",
                                                             document_model_path=model_file))
    inp = ModuleInput(path=str(pdf), kind="document", filename="doc.pdf", sha256="0" * 64, meta={}, previous={})
    return gen.analyse(inp)


def test_invalid_output_marks_the_capability_failed_not_completed(tmp_path, model_file, monkeypatch):
    out = _run_document(tmp_path, monkeypatch,
                        _adapter(output={"ai_probability": float("nan"), "uncertainty": None, "calibrated": True}),
                        model_file)
    assert "document_ai_content_analysis" not in out.capabilities_completed
    assert out.scores.get("ai_likelihood") is None and out.scores["document_ai_outcome"] == "failed"


def test_uncalibrated_output_is_not_a_completed_capability(tmp_path, model_file, monkeypatch):
    out = _run_document(tmp_path, monkeypatch,
                        _adapter(output={"ai_probability": 0.2, "uncertainty": 0.1, "calibrated": False}), model_file)
    assert "document_ai_content_analysis" not in out.capabilities_completed
    assert out.scores["document_ai_outcome"] == "rejected_uncalibrated"


def test_plausible_probability_from_an_uncalibrated_model_never_completes(tmp_path, model_file, monkeypatch):
    """A plausible-looking probability alone is not evidence: only calibrated: true completes the check."""
    out = _run_document(tmp_path, monkeypatch,
                        _adapter(output={"ai_probability": 0.5, "uncertainty": 0.5, "calibrated": False}), model_file)
    assert "document_ai_content_analysis" not in out.capabilities_completed


def test_raising_adapter_is_a_failed_check(tmp_path, model_file, monkeypatch):
    out = _run_document(tmp_path, monkeypatch, _adapter(predict_error=RuntimeError("boom")), model_file)
    assert "document_ai_content_analysis" not in out.capabilities_completed
    assert out.scores["document_ai_outcome"] == "failed"


def test_valid_calibrated_output_completes_the_capability(tmp_path, model_file, monkeypatch):
    out = _run_document(tmp_path, monkeypatch, _adapter(), model_file)
    assert "document_ai_content_analysis" in out.capabilities_completed
    assert out.scores["ai_likelihood"] == 0.3 and out.scores["document_ai_outcome"] == "completed"


def test_default_install_has_no_document_model_and_flags():
    """No validated document model ships. The default capability stays unavailable and the default policy FLAGs."""
    assert da.REGISTERED == {}
    result = run(facts("document", completed={"generator_detection": ["metadata_tags"]}, ai_likelihood=None))
    assert "AI-001" in {f["policy_id"] for f in result["flags"]}


# ---------- 5. Publication authorisation is separate from the automated verdict ----------

def _review(outcome):
    import uuid
    return SimpleNamespace(outcome=outcome, id=uuid.uuid4())


def test_reviewer_approval_cannot_publish_a_block():
    state = publication_state("BLOCK", [_review("approve")])
    assert state["publication_authorized"] is False and state["automated_verdict"] == "BLOCK"


def test_flag_requires_an_approval_and_keeps_the_verdict():
    assert publication_state("FLAG", [])["publication_authorized"] is False
    state = publication_state("FLAG", [_review("approve")])
    assert state["publication_authorized"] is True and state["automated_verdict"] == "FLAG"


def test_a_later_rejection_closes_the_gate_even_for_go():
    assert publication_state("GO", [_review("reject")])["publication_authorized"] is False


def test_unknown_verdict_is_never_publishable():
    assert publication_state("MAYBE", [_review("approve")])["publication_authorized"] is False


# ---------- V6: whole-module requirements and empty capability lists ----------

def _whole_module_cfg(module):
    cfg = config()
    caps = dict(cfg["mandatory_capabilities"])
    caps.pop(module, None)
    return config(mandatory_capabilities=caps)


@requires_opa
def test_whole_module_completed_with_an_unavailable_required_capability_is_flag(opa_mode):
    """identity_consent is mandatory as a whole module. identity_matching is required and unavailable, so it must not pass
    even though the module status is 'completed'."""
    f = facts("image")
    f["modules"]["identity_consent"] = "completed"
    f["capabilities_completed"]["identity_consent"] = [c for c in f["capabilities_completed"]["identity_consent"]
                                                      if c != "identity_matching"]
    f["capabilities_attempted"]["identity_consent"] = list(f["capabilities_completed"]["identity_consent"])
    f["capability_states"] = reg.applicability_facts("image", f["modules"], f["capabilities_attempted"],
                                                     f["capabilities_completed"])["capability_states"]
    flags = module_flags(run(f, _whole_module_cfg("identity_consent")), "identity_consent")
    assert flags and flags[0]["unresolved_capabilities"] == []


def _whole_module_facts(completed_caps):
    f = facts("image")
    f["modules"]["identity_consent"] = "completed"
    att = list(reg.applicable("identity_consent", "image"))
    f["capabilities_attempted"]["identity_consent"] = att
    f["capabilities_completed"]["identity_consent"] = completed_caps
    f["capability_states"] = reg.applicability_facts("image", f["modules"], f["capabilities_attempted"],
                                                     f["capabilities_completed"])["capability_states"]
    return f


@requires_opa
def test_whole_module_with_an_unattempted_required_capability_is_flag(opa_mode):
    """identity_matching is required by the whole-module requirement and was never attempted: must not pass."""
    done = [c for c in reg.applicable("identity_consent", "image") if c != "identity_matching"]
    assert module_flags(run(_whole_module_facts(done), _whole_module_cfg("identity_consent")), "identity_consent")


@requires_opa
def test_whole_module_with_every_required_capability_completed_passes(opa_mode):
    """Both sides of the rule: when every mandatory-eligible applicable capability completed, the module resolves."""
    everything = list(reg.applicable("identity_consent", "image"))
    assert module_flags(run(_whole_module_facts(everything), _whole_module_cfg("identity_consent")),
                        "identity_consent") == []


@requires_opa
def test_empty_capability_list_never_passes_a_named_requirement(opa_mode):
    """Validation rejects an empty list, and the Rego rule must fail closed as well."""
    cfg = config(mandatory_capabilities={"metadata_forensics": []})
    assert module_flags(run(facts("image"), cfg), "metadata_forensics")


@requires_opa
def test_mandatory_eligible_facts_are_registry_derived(opa_mode):
    f = facts("image")
    assert "identity_matching" in f["mandatory_eligible"]["identity_consent"]
    assert "face_detection" not in f["mandatory_eligible"]["identity_consent"]
    assert "image_ai_classifier" in f["mandatory_eligible"]["generator_detection"]


# ---------- V6 Part A3: malformed and unsafe policy values ----------

def test_null_mandatory_modules_with_capabilities_is_an_error_not_a_crash():
    errors = registry.validate_policy({"mandatory_modules": None,
                                       "mandatory_capabilities": {"rights_radar": ["exact_hash"]}})
    assert errors and any(e["field"] == "mandatory_modules" for e in errors)


@pytest.mark.parametrize("cfg", [
    {"block_similarity": "0.9"},
    {"block_similarity": float("nan")},
    {"block_similarity": float("inf")},
    {"block_similarity": True},
    {"max_ai_likelihood": 1.5},
    {"max_ai_likelihood": -0.1},
    {"require_consent": "false"},
    {"require_consent": 0},
    {"require_ai_detection": None},
    {"mandatory_modules": "generator_detection"},
    {"mandatory_modules": [1, 2]},
    {"mandatory_modules": []},
    {"mandatory_modules": ["generator_detection", "generator_detection"]},
    {"mandatory_capabilities": ["exact_hash"]},
    {"mandatory_capabilities": {"rights_radar": "exact_hash"}},
    {"mandatory_capabilities": {"rights_radar": [1]}},
    {"mandatory_capabilities": {"rights_radar": []}},
    {"mandatory_capabilities": {"rights_radar": ["exact_hash", "exact_hash"]}},
    {"mandatory_capabilities": {"not_a_module": ["x"]}},
    {"mandatory_capabilities": {"rights_radar": ["made_up"]}},
    {"mandatory_capabilities": {"rights_radar": ["exif_checks"]}},
])
def test_malformed_policy_values_are_rejected_without_raising(cfg):
    errors = registry.validate_policy({**pc.load_config("india"), **cfg})
    assert errors, cfg


def test_validation_never_raises_for_nonsense_input():
    for bad in (None, [], "policy", 3, {"mandatory_modules": {"a": 1}}, {"mandatory_capabilities": None},
                {"mandatory_capabilities": {"rights_radar": None}}):
        assert isinstance(registry.validate_policy(bad if isinstance(bad, dict) else {"x": bad}), list)
    assert registry.validate_policy(None)  # non-mapping input is itself an error


def test_yaml_string_is_not_coerced_into_a_different_policy():
    from app.services.policy_service import parse_config
    from app.core.exceptions import InvalidPolicy
    with pytest.raises(InvalidPolicy):
        parse_config("require_consent: 'false'\n")
    with pytest.raises(InvalidPolicy):
        parse_config("block_similarity: .nan\n")
    with pytest.raises(InvalidPolicy):
        parse_config("mandatory_modules: null\n")
    with pytest.raises(InvalidPolicy):
        parse_config("- just\n- a list\n")
    with pytest.raises(InvalidPolicy):
        parse_config("max_ai_likelihood: [oops\n")



def test_document_adapter_rejects_unhashable_output_spec_fields_without_crashing():
    class MalformedAdapter:
        name = "malformed"
        version = "1"
        metadata = {
            "model_name": "malformed", "model_version": "1", "model_source": "test",
            "model_licence": "MIT", "supported_formats": ["pdf"], "input_spec": {"text": "string"},
            "output_spec": {"fields": ["ai_probability", ["uncertainty"]]},
            "training_data": "test dataset", "validation_data": {"description": "test", "n_samples": 1,
                                "report_id": "r1"},
            "validation_report": {"id": "r1", "file": "report.json", "sha256": "0" * 64},
            "calibration": {"method": "test", "report_id": "r1", "validated": True},
            "evaluation_metrics": {"accuracy": 0.9}, "known_limitations": ["test only"],
            "validation_status": "validated",
        }
    errors = da.validate_adapter_class(MalformedAdapter)
    assert any("list of non-empty strings" in error for error in errors)


def test_policy_integrity_summary_preserves_server_source_diagnostics():
    output = {"scores": {"policy_config_checksum": "a" * 64,
                         "local_rego_bundle_checksum": "b" * 64,
                         "remote_rego_bundle_checksum": "c" * 64,
                         "remote_sources_before": "before", "remote_sources_after": "after",
                         "remote_sources_before_available": True, "remote_sources_after_available": True,
                         "remote_sources_before_match": True, "remote_sources_after_match": False,
                         "remote_sources_stable": False,
                         "rego_bundle_verified": False, "policy_integrity_complete": False,
                         "opa_executed": True, "opa_mode": "server"}}
    summary = policy_integrity(output)
    assert summary["remote_sources_before"] == "before"
    assert summary["remote_sources_after"] == "after"
    assert summary["remote_sources_before_match"] is True
    assert summary["remote_sources_after_match"] is False
    assert summary["remote_sources_stable"] is False


def test_opa_server_source_diagnostics_are_carried_into_module_scores_and_signed_summary(monkeypatch):
    from types import SimpleNamespace
    from app.modules.base import ModuleInput
    run_info = {
        "mode": "server", "opa_version": None,
        "local_rego_bundle_checksum": "a" * 64, "remote_rego_bundle_checksum": "b" * 64,
        "remote_sources_before": "before", "remote_sources_after": "after",
        "remote_sources_before_available": True, "remote_sources_after_available": True,
        "remote_sources_before_match": True, "remote_sources_after_match": False,
        "remote_sources_stable": False, "rego_bundle_verified": False,
        "rego_bundle_note": "server revision could not be bound",
    }
    monkeypatch.setattr(pc, "evaluate", lambda _document: ({"blocks": [], "flags": []}, run_info))
    monkeypatch.setattr(pc, "get_settings", lambda: SimpleNamespace(policy_dir="policies"))
    inp = ModuleInput(path="unused", kind="image", filename="sample.png", sha256="0" * 64,
                      policy={"config": config(), "version": "test"}, previous={})
    output = pc.analyse(inp).model_dump(mode="json")
    assert output["scores"]["remote_sources_before"] == "before"
    assert output["scores"]["remote_sources_after"] == "after"
    assert output["scores"]["remote_sources_stable"] is False
    summary = policy_integrity(output)
    assert summary["remote_sources_before"] == "before"
    assert summary["remote_sources_after"] == "after"
    assert summary["rego_bundle_verified"] is False
    assert summary["integrity_complete"] is False


def test_malformed_nested_policy_in_analysis_becomes_policy_invalid_not_exception():
    from app.modules.base import ModuleInput
    bad = {**pc.DEFAULTS, "mandatory_capabilities": {"rights_radar": [["exact_hash"]]}}
    inp = ModuleInput(path="unused", kind="image", filename="sample.png", sha256="0" * 64,
                      policy={"config": bad, "version": "test"}, previous={})
    output = pc.analyse(inp)
    assert output.status == "failed"
    assert any(f.code == "POLICY-INVALID" for f in output.findings)
    assert output.scores["opa_executed"] is False
