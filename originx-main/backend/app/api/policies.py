import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends
from app.core.dependencies import Context, context, require
from app.core.exceptions import InvalidPolicy, Unavailable
from app.database.models import Policy
from app.modules import capability_registry as registry
from app.modules.policy_compliance.service import evaluate, load_config
from app.schemas.asset import Envelope
from app.schemas.policy import PolicyCreate, PolicyEvaluate, PolicyOut
from app.services import policy_service, policy_weakening
from app.services.notification_service import record
from app.utils.hashing import sha256_json
from app.utils.policy_integrity import policy_config_checksum

router = APIRouter(prefix="/policies", tags=["policies"])


def weakened(old: dict, new: dict) -> list[str]:
    """Names of mandatory settings that the new effective configuration relaxes. Recorded in the audit entry."""
    return policy_weakening.compare(old, new)["weakened"]


@router.post("", status_code=201)
def create(body: PolicyCreate, ctx: Context = Depends(require())):
    """Creates a policy, or a new version of the policy with the same name and region.

    Only administrators reach this route. Changes are compared as effective configurations. A change that weakens
    any mandatory requirement needs a reason, and the audit entry records both effective configurations, the
    removed and relaxed items, the versions and checksums, the administrator and the timestamp. A first policy is
    compared against the regional defaults.
    """
    config = policy_service.parse_config(body.config_yaml)
    policy = ctx.db.scalar(ctx.repo.query(Policy, Policy.name == body.name, Policy.region == body.region))
    previous = policy_service.latest(ctx.repo, policy.id) if policy else None
    if previous is not None and not body.reason:
        raise InvalidPolicy("A reason is required to change an existing policy",
                            [{"field": "reason", "message": "reason is required for a new policy version"}])

    baseline = load_config(body.region, previous.config) if previous else load_config(body.region)
    new_effective = load_config(body.region, config)
    errors = registry.validate_policy(new_effective)
    if errors:
        raise InvalidPolicy("The effective policy is invalid", errors)
    report = policy_weakening.compare(baseline, new_effective)
    if report["weakened"] and not (body.reason or "").strip():
        raise InvalidPolicy("A reason is required because this change weakens a mandatory requirement",
                            [{"field": "reason", "message": "reason is required when a mandatory requirement is weakened",
                              "weakened": report["weakened"]}])

    if policy is None:
        policy = ctx.repo.add(Policy, name=body.name, region=body.region)
    version = policy_service.add_version(ctx.repo, policy, config, ctx.user_id)
    details = {
        "version": version.version, "checksum": version.checksum, "reason": body.reason,
        "new_config": config, "new_effective_config": new_effective,
        "new_effective_checksum": sha256_json(new_effective),
        "previous_version": previous.version if previous else None,
        "previous_config": previous.config if previous else None,
        "previous_checksum": previous.checksum if previous else None,
        "previous_effective_config": baseline if previous else None,
        "previous_effective_checksum": sha256_json(baseline) if previous else None,
        "compared_against": "previous_version" if previous else "regional_defaults",
        "weakens_defaults": bool(report["weakened"]) if previous is None else False,
        "weakened": report["weakened"],
        "removed_modules": report["removed_modules"],
        "removed_capabilities": report["removed_capabilities"],
        "relaxed_requirements": report["relaxed_requirements"],
        "relaxed_settings": report["relaxed_settings"],
        "capability_labels": report["capability_labels"],
        "other_changes": report["other_changes"],
        "administrator_id": str(ctx.user_id),
        "recorded_at": datetime.now(timezone.utc).isoformat(),
    }
    record(ctx.repo, ctx.user_id, "policy.versioned", "policy", policy.id, details)
    return {"success": True, "data": {"id": str(policy.id), "version": version.version,
                                      "checksum": version.checksum, "config": config,
                                      "weakened": report["weakened"]}}


@router.get("", response_model=Envelope[list[PolicyOut]])
def list_policies(region: str | None = None, ctx: Context = Depends(context)):
    return {"data": ctx.repo.all(Policy, *([Policy.region == region] if region else []))}


@router.get("/{policy_id}")
def get(policy_id: uuid.UUID, ctx: Context = Depends(context)):
    policy = ctx.repo.get(Policy, policy_id)
    version = policy_service.latest(ctx.repo, policy.id)
    return {"success": True, "data": {"id": str(policy.id), "name": policy.name, "region": policy.region,
                                      "version": version.version, "config": version.config,
                                      "checksum": version.checksum}}


@router.post("/{policy_id}/evaluate")
def dry_run(policy_id: uuid.UUID, body: PolicyEvaluate, ctx: Context = Depends(context)):
    """Dry run. Uses the same validation and the same registry-derived applicability facts as a real evaluation.

    Caller-supplied applicability fields are ignored and recomputed from the supplied module outputs.
    """
    policy = ctx.repo.get(Policy, policy_id)
    version = policy_service.latest(ctx.repo, policy.id)
    config = load_config(policy.region, version.config)
    policy_service.validate_effective(config)
    media = body.facts.get("media_kind", "image")
    if media not in registry.MEDIA_KINDS:
        raise InvalidPolicy("Unknown media_kind", [{"field": "facts.media_kind", "value": media}])
    supplied = {k: v for k, v in body.facts.items() if k not in {"registry", "applicable", "capability_states",
                                                                  "applicability_media_kind"}}
    empty = {"media_kind": media, "modules": {}, "capabilities_attempted": {}, "capabilities_completed": {},
             "ai_likelihood": None, "ai_tool_tag": False, "ai_disclosed": False,
             "rights_matches": [], "consents": [], "undeclared_identities": 0, "review_findings": [],
             "module_scores": {}}
    facts = {**empty, **supplied, "media_kind": media}
    derived = registry.applicability_facts(media, facts["modules"], facts["capabilities_attempted"],
                                           facts["capabilities_completed"], facts.get("module_scores", {}))
    # Module scores are only inputs to the trusted applicability derivation. Do not send them to OPA or persist them
    # again in the policy input artifact; this avoids duplicating consent/identity details unnecessarily.
    facts.pop("module_scores", None)
    try:
        result, _run = evaluate({"region": policy.region, "config": config, "facts": {**facts, **derived}})
    except RuntimeError as exc:
        raise Unavailable(str(exc)) from exc
    record(ctx.repo, ctx.user_id, "policy.evaluated", "policy", policy.id, {"version": version.version})
    return {"success": True, "data": {**result, "policy_config_checksum": policy_config_checksum(config)}}
