"""Module 7. Evaluates facts with OPA/Rego.

Fail-closed behaviour:
- An invalid configuration (unknown module or capability, wrong module, empty list, ineligible capability) makes
  this module failed, so the verdict is FLAG. Nothing is evaluated with it.
- If OPA cannot run, the module is unavailable and the verdict is FLAG.
- Only a successful OPA result can contribute to GO.
- Missing, malformed or inconsistent applicability facts are unresolved. They are never read as not applicable.

Integrity
- CLI mode: the Rego bytes are snapshotted once, OPA runs on the snapshot, and the bundle is verified only if the
  snapshot is unchanged afterwards.
- Server mode: the server's loaded policy sources are compared with the local files. A successful evaluation request
  is not evidence of which bundle the server ran.
"""
import json
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
import httpx
import yaml
from app.core.config import get_settings
from app.modules import capability_registry as registry
from app.modules.base import Finding, ModuleInput, ModuleOutput
from app.utils.policy_integrity import (inspect_remote_sources, make_snapshot_dir, policy_config_checksum,
                                        rego_bundle_checksum, rego_files, remove_snapshot_dir, snapshot_rego_bundle,
                                        verify_snapshot_unchanged)

NAME = "policy_compliance"
REGIONS = ("india", "eu", "us", "organisation")

# AI-generation detection is mandatory by default. Each media kind is checked only against its own capability.
# An organisation may change these through an authorised, audited policy update.
DEFAULTS = {"block_similarity": 0.9, "max_ai_likelihood": 0.8, "require_ai_disclosure": True,
            "require_consent": True, "require_ai_detection": True, "require_policy_integrity": True,
            "mandatory_modules": ["generator_detection", "metadata_forensics", "rights_radar", "identity_consent"],
            "mandatory_capabilities": {
                "generator_detection": ["image_ai_classifier", "video_frame_ai_classifier",
                                        "audio_ai_classifier", "document_ai_content_analysis"],
                "metadata_forensics": ["exif_checks", "timestamp_checks"],
                "rights_radar": ["exact_hash", "perceptual_hash"]}}


def load_config(region: str, override: dict | None = None) -> dict:
    """Merge built-in defaults, the regional file and an override. Callers must validate the result."""
    path = Path(get_settings().policy_dir) / region / "policy.yaml"
    base = yaml.safe_load(path.read_text()) if path.exists() else {}
    return {**DEFAULTS, **(base or {}), **(override or {})}


def build_facts(inp: ModuleInput) -> dict:
    p = inp.previous

    def scores(name):
        o = p.get(name, {})
        return o.get("scores", {}) if o.get("status") in ("completed", "partial") else {}

    findings = [f for o in p.values() if o["status"] != "demo" for f in o["findings"]]
    modules = {k: v["status"] for k, v in p.items()}
    attempted = {k: v.get("capabilities_attempted", []) for k, v in p.items()}
    completed = {k: v.get("capabilities_completed", []) for k, v in p.items()}
    module_scores = {k: v.get("scores", {}) for k, v in p.items()}
    return {
        # Registry-derived: registry, applicable, applicability_media_kind and capability_states for every module.
        **registry.applicability_facts(inp.kind, modules, attempted, completed, module_scores),
        "modules": modules,
        "capabilities_attempted": attempted,
        "capabilities_completed": completed,
        "ai_likelihood": scores("generator_detection").get("ai_likelihood"),
        "ai_tool_tag": any(f["code"] == "AI_TOOL_TAG" for o in p.values() for f in o["findings"]),
        "ai_disclosed": bool(inp.declared.get("ai_disclosed")),
        "rights_matches": [{"id": f["data"]["reference_id"], "similarity": f["data"]["similarity"],
                            "strength": f["data"]["strength"], "licence": f["data"]["licence_status"]}
                           for f in findings if f["code"] == "RIGHTS_MATCH"],
        "consents": scores("identity_consent").get("consents", []),
        "undeclared_identities": scores("identity_consent").get("undeclared_identities", 0),
        "review_findings": sorted({f["code"] for f in findings if f["severity"] == "review"}),
    }


def evaluate(document: dict, policy_dir: str | None = None) -> tuple[dict, dict]:
    """Return (result, run). run says how OPA executed and what integrity could be verified.

    Raises RuntimeError when OPA did not run. The run dict always has mode, opa_version, local_rego_bundle_checksum,
    remote_rego_bundle_checksum, rego_bundle_verified and rego_bundle_note.
    """
    s = get_settings()
    policy_dir = policy_dir or s.policy_dir
    local, local_info = rego_bundle_checksum(policy_dir)
    if s.opa_url:
        before = inspect_remote_sources(s.opa_url, policy_dir)
        try:
            res = httpx.post(f"{s.opa_url.rstrip('/')}/v1/data/originx/result", json={"input": document}, timeout=15)
            res.raise_for_status()
            result = res.json()["result"]
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            raise RuntimeError("OPA server evaluation failed") from exc
        after = inspect_remote_sources(s.opa_url, policy_dir)
        # Bracketed comparison: the sources matched before and after. Recorded as evidence, but OPA exposes no revision
        # that binds this evaluation to them, so the bundle is never reported as verified in server mode.
        stable = bool(before["sources_match"] and after["sources_match"]
                      and before["remote_checksum"] == after["remote_checksum"])
        if not after["available"] and not before["available"]:
            note = "OPA policy inspection unavailable: server policy state could not be checked"
        elif not stable:
            note = "OPA server policy state changed or did not match local files during evaluation"
        else:
            note = ("OPA server sources matched local files before and after evaluation; OPA exposes no policy "
                    "revision, so the evaluation is not bound to this bundle")
        return result, {"mode": "server", "opa_version": None,
                        "local_rego_bundle_checksum": local,
                        "remote_rego_bundle_checksum": after["remote_checksum"],
                        "remote_sources_before": before["remote_checksum"],
                        "remote_sources_after": after["remote_checksum"],
                        "remote_sources_before_available": bool(before["available"]),
                        "remote_sources_after_available": bool(after["available"]),
                        "remote_sources_before_match": bool(before["sources_match"]),
                        "remote_sources_after_match": bool(after["sources_match"]),
                        "remote_sources_stable": stable,
                        "rego_bundle_verified": False,
                        "rego_bundle_note": note}
    exe = shutil.which(s.opa_binary)
    if not exe:
        raise RuntimeError("OPA is not installed and OPA_URL is not set")
    snapshot = make_snapshot_dir()
    try:
        bundle, _info = snapshot_rego_bundle(policy_dir, snapshot)
        if bundle is None:
            raise RuntimeError("Rego files could not be snapshotted")
        data = [a for rel in _snapshot_files(snapshot) for a in ("--data", str(Path(snapshot) / rel))]
        cmd = [exe, "eval", "--format", "json", *data, "--stdin-input", "data.originx.result"]
        try:
            run = subprocess.run(cmd, input=json.dumps(document), capture_output=True, text=True, timeout=30,
                                 check=True)
            result = json.loads(run.stdout)["result"][0]["expressions"][0]["value"]
        except (subprocess.SubprocessError, KeyError, IndexError, ValueError) as exc:
            raise RuntimeError("OPA evaluation failed") from exc
        verified = verify_snapshot_unchanged(snapshot, bundle)
        return result, {"mode": "cli", "opa_version": opa_version(exe),
                        "local_rego_bundle_checksum": bundle, "remote_rego_bundle_checksum": None,
                        "rego_bundle_verified": verified,
                        "rego_bundle_note": ("OPA executed the snapshot of the local Rego files, unchanged"
                                             if verified else "The Rego snapshot changed during evaluation")}
    finally:
        remove_snapshot_dir(snapshot)


def _snapshot_files(snapshot: str) -> list[str]:
    return [rel for rel, _ in rego_files(snapshot)]


def opa_version(exe: str) -> str | None:
    try:
        out = subprocess.run([exe, "version"], capture_output=True, text=True, timeout=10, check=True).stdout
        match = re.search(r"Version:\s*(\S+)", out)
        return match.group(1) if match else None
    except (subprocess.SubprocessError, OSError):
        return None


def analyse(inp: ModuleInput) -> ModuleOutput:
    out = ModuleOutput(module=NAME, model_name="Open Policy Agent (Rego)", model_version="unknown",
                       limitations=["Sample policies are illustrative and are not legal advice."])
    policy = inp.policy or {}
    config = policy.get("config") or load_config(inp.region)
    policy_version = policy.get("version", "built-in")
    policy_id = policy.get("policy_id")
    out.record("config_load", True)

    errors = registry.validate_policy(config)
    if errors:
        out.record("config_validation", False, "Policy configuration is invalid; nothing was evaluated.")
        out.record("opa_evaluation", False, "Not run: the policy configuration is invalid.")
        out.findings.append(Finding(code="POLICY-INVALID", severity="review",
                                    message="The effective policy configuration is invalid",
                                    data={"effect": "flag", "action": "Correct the policy configuration",
                                          "errors": errors}))
        out.scores = {"opa_executed": False, "opa_mode": None, "opa_version": None, "policy_errors": errors,
                      "policy_version": policy_version, "policy_id": policy_id, "region": inp.region,
                      "policy_integrity_complete": False, "rego_bundle_verified": False}
        out.status = "failed"
        return out
    out.record("config_validation", True)

    checksum = policy_config_checksum(config)
    document = {"region": inp.region, "config": config, "facts": build_facts(inp)}
    integrity_base = {"policy_config_checksum": checksum, "policy_checksum": checksum,
                      "rego_bundle_scope": list(REGIONS)}
    try:
        result, run = evaluate(document)
    except RuntimeError as exc:
        out.record("opa_evaluation", False, str(exc))
        local, local_info = rego_bundle_checksum(get_settings().policy_dir)
        if local is None:
            out.limitations.append(f"Rego bundle checksum could not be calculated: {local_info.get('error')}")
        out.scores = {"opa_executed": False, "opa_mode": None, "opa_version": None,
                      "policy_version": policy_version, "policy_id": policy_id, "region": inp.region,
                      **integrity_base, "rego_bundle_checksum": local,
                      "local_rego_bundle_checksum": local, "remote_rego_bundle_checksum": None,
                      "rego_bundle_verified": False, "rego_bundle_verified_on_server": False,
                      "policy_integrity_complete": False}
        # OPA is the primary capability. Without it nothing was evaluated, so the module is unavailable.
        out.settle()
        out.status = "unavailable"
        return out
    out.record("opa_evaluation", True)
    out.model_version = f"{run['mode']}:{run['opa_version'] or 'unknown'}"
    for key, severity in (("blocks", "high"), ("flags", "review")):
        for item in sorted(result.get(key, []), key=lambda i: (i["policy_id"], i["message"])):
            data = {"effect": key[:-1], "action": item["action"]}
            data.update({k: item[k] for k in ("module", "module_status", "applicability",
                                              "unresolved_capabilities") if k in item})
            out.findings.append(Finding(code=item["policy_id"], severity=severity, message=item["message"],
                                        data=data))
    verified = bool(run["rego_bundle_verified"]) and run["local_rego_bundle_checksum"] is not None
    if run["mode"] == "server" and not verified:
        out.limitations.append("OPA ran on the server. Its policy revision is not verified, so the server-mode "
                               "evaluation is not bound to the local Rego files.")
    if config.get("require_policy_integrity", True) and not verified:
        # An unverifiable policy condition is a review condition, never a silent pass.
        out.findings.append(Finding(code="POLICY-INT-001", severity="review",
                                    message="Policy integrity is not verified: " + run["rego_bundle_note"],
                                    data={"effect": "flag", "action": "Evaluate with the OPA CLI, or record an "
                                          "authorised decision to waive require_policy_integrity"}))
    out.scores = {"blocks": len(result.get("blocks", [])), "flags": len(result.get("flags", [])),
                  "opa_executed": True, "opa_mode": run["mode"], "opa_version": run["opa_version"],
                  "region": inp.region, "policy_version": policy_version, "policy_id": policy_id,
                  "evaluated_at": datetime.now(timezone.utc).isoformat(),
                  **integrity_base,
                  "local_rego_bundle_checksum": run["local_rego_bundle_checksum"],
                  "rego_bundle_checksum": run["local_rego_bundle_checksum"],
                  "remote_rego_bundle_checksum": run["remote_rego_bundle_checksum"],
                  "remote_sources_before": run.get("remote_sources_before"),
                  "remote_sources_after": run.get("remote_sources_after"),
                  "remote_sources_before_available": run.get("remote_sources_before_available"),
                  "remote_sources_after_available": run.get("remote_sources_after_available"),
                  "remote_sources_before_match": run.get("remote_sources_before_match"),
                  "remote_sources_after_match": run.get("remote_sources_after_match"),
                  "remote_sources_stable": run.get("remote_sources_stable"),
                  "rego_bundle_verified": verified,
                  "rego_bundle_verified_on_server": bool(run["mode"] == "server" and verified),
                  "rego_bundle_note": run["rego_bundle_note"],
                  "policy_integrity_complete": verified}
    out.artifacts.append({"type": "policy_input", "data": document})
    return out.settle()
