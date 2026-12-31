import logging
import os
from datetime import timedelta
from sqlalchemy import delete, select, update
from app.core.config import get_settings
from app.core.exceptions import Conflict
from app.database.connection import new_session
from app.database.models import Asset, Decision, Evidence, Job, ModuleResult, RightsAsset, now
from app.database.repositories import Repo
from app.modules.base import ModuleInput, ModuleOutput
from app.modules.registry import PIPELINE
from app.services import asset_service, consent_service, evidence_service, policy_service, provenance_service
from app.services.notification_service import record
from app.services.storage_service import storage
from app.utils.hashing import sha256_bytes

log = logging.getLogger("originx.analysis")
DONE = ("completed", "failed", "cancelled")


class Cancelled(Exception):
    pass


def create_job(ctx, asset_id, region: str, declared: dict, key: str | None) -> Job:
    asset = asset_service.get_asset(ctx, asset_id)
    if key:
        existing = ctx.db.scalar(ctx.repo.query(Job, Job.idempotency_key == key))
        if existing:
            if existing.asset_id != asset.id:
                raise Conflict("Idempotency key was already used for another asset")
            return existing
    job = ctx.repo.add(Job, asset_id=asset.id, requested_by=ctx.user_id, region=region, context=declared,
                       idempotency_key=key)
    record(ctx.repo, ctx.user_id, "analysis.queued", "analysis", job.id)
    return job


def cancel(ctx, job_id) -> Job:
    job = ctx.repo.get(Job, job_id)
    if job.status in DONE:
        raise Conflict(f"Analysis is already {job.status}")
    job.cancel_requested = True
    if job.status == "queued":
        job.status, job.finished_at = "cancelled", now()
    record(ctx.repo, ctx.user_id, "analysis.cancel_requested", "analysis", job.id)
    return job


EXPECTED_MODULES = tuple(name for name, _ in PIPELINE)


def decide(outputs: dict, expected: tuple = EXPECTED_MODULES) -> dict:
    """Fail-safe, rule-driven verdict. Module scores are never averaged.

    Python enforces system-level safety nets: a missing or failed policy result, missing module outputs,
    failed modules and demo output all prevent GO. Mandatory-check gaps (unavailable, partial or missing
    mandatory modules, and missing AI detection) are enforced by the Rego policy, which is the only source
    of BLOCK and of configured FLAG conditions. Non-mandatory gaps are disclosed in not_assessed and never
    counted as passed checks.
    """
    triggers: list[dict] = []

    def add(pid, effect, message, action):
        triggers.append({"policy_id": pid, "effect": effect, "message": message, "action": action})

    policy = outputs.get("policy_compliance")
    if policy is None or policy.get("status") != "completed":
        add("SYSTEM-POLICY", "flag", "Policies could not be evaluated", "Do not publish until policies run")
    else:
        for f in policy.get("findings", []):
            add(f["code"], f["data"]["effect"], f["message"], f["data"]["action"])
    missing = [name for name in expected if name not in outputs]
    for name in missing:
        add("SYSTEM-MISSING", "flag", f"{name} produced no output; the analysis is incomplete",
            "Re-run the analysis")
    known = ("completed", "partial", "unavailable", "failed", "not_applicable", "demo")
    for name, o in outputs.items():
        if o.get("status") not in known:
            add("SYSTEM-STATUS", "flag", f"{name} returned an unrecognised status", "Re-run the analysis")
        if o.get("status") == "failed":
            add("SYSTEM-FAILED", "flag", f"{name} failed", "Re-run the analysis")
        if o.get("status") == "demo":
            add("SYSTEM-DEMO", "flag", f"{name} returned demo data, not a forensic finding", "Disable demo mode")
    effects = {t["effect"] for t in triggers}
    verdict = "BLOCK" if "block" in effects else "FLAG" if "flag" in effects else "GO"
    not_assessed = sorted([k for k, v in outputs.items() if v.get("status") in ("unavailable", "partial", "failed", "demo")]
                          + missing)
    capability_gaps = {k: v["capabilities_unavailable"] for k, v in outputs.items() if v.get("capabilities_unavailable")}
    explanations = [f"{t['policy_id']}: {t['message']}" for t in triggers]
    if verdict == "GO":
        explanations.append("No configured blocking or review condition remains.")
        if not_assessed:
            explanations.append("Some non-mandatory capabilities were not assessed; see not_assessed.")
    return {"verdict": verdict, "risk_level": {"BLOCK": "high", "FLAG": "medium", "GO": "low"}[verdict],
            "triggers": triggers, "policy_ids": sorted({t["policy_id"] for t in triggers}),
            "explanations": explanations, "required_actions": sorted({t["action"] for t in triggers}),
            "module_status": {k: v["status"] for k, v in outputs.items()},
            "not_assessed": not_assessed, "capability_gaps": capability_gaps, "missing_modules": missing}


def claim(db, job_id) -> bool:
    """Atomic claim, so two workers can never run the same job."""
    done = db.execute(update(Job).where(Job.id == job_id, Job.status == "queued")
                      .values(status="running", attempts=Job.attempts + 1, heartbeat_at=now(), error=None))
    db.commit()
    return done.rowcount == 1


def run_job(job_id) -> None:
    db = new_session()  # service session: every query below is scoped to the job's organisation
    path = None
    try:
        if not claim(db, job_id):
            return
        job = db.get(Job, job_id)
        repo = Repo(db, job.organisation_id)
        asset = repo.get(Asset, job.asset_id)
        data = storage().get(get_settings().media_bucket, asset.storage_path)
        if sha256_bytes(data) != asset.sha256:
            raise RuntimeError("Stored file failed its integrity check")
        path = asset_service.temp_file(data, asset.filename)
        references = [{"id": str(r.id), "title": r.title, "owner": r.owner, "licence_status": r.licence_status,
                       "sha256": r.sha256, "fingerprint": r.fingerprint}
                      for r in repo.all(RightsAsset, RightsAsset.active.is_(True))]

        def save(name, content, mime):
            key = f"{job.organisation_id}/{job.id}/{job.attempts}-{name}"
            return storage().put(get_settings().evidence_bucket, key, content, mime)

        inp = ModuleInput(path=path, kind=asset.kind, filename=asset.filename, sha256=asset.sha256, meta=asset.meta,
                          declared=job.context, references=references, consents=consent_service.all_dicts(repo),
                          policy=policy_service.effective(repo, job.region), region=job.region, save_artifact=save)
        db.execute(delete(ModuleResult).where(ModuleResult.job_id == job.id))
        db.commit()
        for index, (name, run) in enumerate(PIPELINE):
            db.refresh(job)
            if job.cancel_requested:
                raise Cancelled
            try:
                out = run(inp)
            except Exception as exc:
                log.exception("Module %s failed", name)
                out = ModuleOutput(module=name, status="failed", limitations=[f"Error: {type(exc).__name__}"])
            inp.previous[name] = out.model_dump(mode="json")
            repo.add(ModuleResult, job_id=job.id, module=name, status=out.status, output=inp.previous[name])
            job.progress, job.heartbeat_at = int((index + 1) * 90 / len(PIPELINE)), now()
            db.commit()
        finalise(db, repo, job, asset, inp)
    except Cancelled:
        finish(db, job_id, "cancelled")
    except Exception as exc:
        log.exception("Analysis %s failed", job_id)
        db.rollback()
        job = db.get(Job, job_id)
        retry = job.attempts < get_settings().job_max_attempts
        finish(db, job_id, "queued" if retry else "failed", f"{type(exc).__name__}: analysis could not finish")
    finally:
        db.close()
        if path:
            os.unlink(path)


def finish(db, job_id, status: str, error: str | None = None) -> None:
    job = db.get(Job, job_id)
    job.status, job.error, job.finished_at = status, error, None if status == "queued" else now()
    db.commit()


def policy_integrity(policy_output: dict) -> dict:
    """Hashes and execution facts for the signed evidence. Missing values are recorded as None, never guessed.

    rego_bundle_verified is true only when the executed CLI snapshot was unchanged. Server source-list checks are
    diagnostic only because OPA does not bind the evaluation response to an exposed policy revision.
    """
    sc = policy_output.get("scores", {}) if isinstance(policy_output, dict) else {}
    verified = bool(sc.get("rego_bundle_verified"))
    return {"policy_config_checksum": sc.get("policy_config_checksum"),
            "local_rego_bundle_checksum": sc.get("local_rego_bundle_checksum"),
            "remote_rego_bundle_checksum": sc.get("remote_rego_bundle_checksum"),
            "remote_sources_before": sc.get("remote_sources_before"),
            "remote_sources_after": sc.get("remote_sources_after"),
            "remote_sources_before_available": sc.get("remote_sources_before_available"),
            "remote_sources_after_available": sc.get("remote_sources_after_available"),
            "remote_sources_before_match": sc.get("remote_sources_before_match"),
            "remote_sources_after_match": sc.get("remote_sources_after_match"),
            "remote_sources_stable": sc.get("remote_sources_stable"),
            "rego_bundle_checksum": sc.get("rego_bundle_checksum"),
            "rego_bundle_scope": sc.get("rego_bundle_scope"),
            "rego_bundle_verified": verified,
            "rego_bundle_note": sc.get("rego_bundle_note"),
            "policy_id": sc.get("policy_id"), "policy_version": sc.get("policy_version"),
            "region": sc.get("region"), "opa_executed": sc.get("opa_executed", False),
            "opa_execution_mode": sc.get("opa_mode"), "opa_mode": sc.get("opa_mode"),
            "opa_version": sc.get("opa_version"),
            "rego_bundle_verified_on_server": bool(sc.get("rego_bundle_verified_on_server")),
            "evaluated_at": sc.get("evaluated_at"),
            "integrity_complete": bool(sc.get("policy_integrity_complete")) and bool(sc.get("opa_executed"))
            and verified}


def finalise(db, repo, job, asset, inp) -> None:
    verdict = decide(inp.previous)
    decision = repo.add(Decision, job_id=job.id, asset_id=asset.id, verdict=verdict["verdict"],
                        risk_level=verdict["risk_level"], details=verdict)
    bundle = {"analysis_id": str(job.id), "created_at": now().isoformat(),
              "asset": {"id": str(asset.id), "filename": asset.filename, "sha256": asset.sha256,
                        "size": asset.size, "mime": asset.mime},
              "declared": job.context, "modules": inp.previous, "decision": verdict,
              "policy_version": inp.policy["version"],
              "policy_integrity": policy_integrity(inp.previous.get("policy_compliance", {})),
              "model_versions": {k: v["model_version"] for k, v in inp.previous.items()}}
    digest, signature, public_key = evidence_service.sign(bundle)
    evidence = repo.add(Evidence, job_id=job.id, bundle=bundle, digest=digest, signature=signature,
                        public_key=public_key)
    provenance_service.build(repo, asset, job, inp.previous, evidence.id, decision)
    record(repo, job.requested_by, "analysis.completed", "analysis", job.id, {"verdict": verdict["verdict"]})
    job.status, job.progress, job.finished_at = "completed", 100, now()
    db.commit()


def recover_stale(minutes: int = 15) -> None:
    db = new_session()
    try:
        cutoff = now() - timedelta(minutes=minutes)
        for job in db.scalars(select(Job).where(Job.status == "running", Job.heartbeat_at < cutoff)):
            job.status = "queued" if job.attempts < get_settings().job_max_attempts else "failed"
        db.commit()
    finally:
        db.close()
