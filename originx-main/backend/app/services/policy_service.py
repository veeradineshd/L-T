import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from app.core.exceptions import InvalidPolicy
from app.modules import capability_registry as registry
from app.database.models import Policy, PolicyVersion
from app.database.repositories import Repo
from app.modules.policy_compliance.service import DEFAULTS, load_config
from app.utils.hashing import sha256_json


class PolicyConfig(BaseModel):
    """Only parameters are configurable; users cannot upload Rego code.

    Strict types: no coercion of strings to numbers or booleans, no NaN or infinity, and no unknown keys.
    """
    model_config = ConfigDict(extra="forbid", strict=True)
    block_similarity: float | None = Field(None, ge=0.5, le=1, allow_inf_nan=False)
    max_ai_likelihood: float | None = Field(None, ge=0, le=1, allow_inf_nan=False)
    require_ai_disclosure: bool | None = None
    require_consent: bool | None = None
    require_ai_detection: bool | None = None
    require_policy_integrity: bool | None = None
    mandatory_modules: list[str] | None = None
    mandatory_capabilities: dict[str, list[str]] | None = None


def _invalid(message: str, details: list[dict]) -> InvalidPolicy:
    return InvalidPolicy(message, details)


def parse_config(yaml_text: str) -> dict:
    """Parse and validate a policy. Every problem is a structured 422; nothing is coerced or silently dropped.

    Validation runs on the effective configuration (defaults merged with the user's values), so a change that leaves a
    dependent requirement inconsistent is rejected, not ignored.
    """
    try:
        raw = yaml.safe_load(yaml_text)
    except yaml.YAMLError as exc:
        raise _invalid("Policy YAML could not be parsed", [{"field": "config_yaml", "message": "malformed YAML"}]) from exc
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise _invalid("Policy must be a mapping of settings", [{"field": "config_yaml",
                                                                "message": "top level must be a mapping"}])
    nulls = [{"field": key, "message": f"{key} must not be null; omit the key to use the default"}
             for key, value in raw.items() if value is None]
    if nulls:
        raise _invalid("Policy contains explicit null values", nulls)
    try:
        config = PolicyConfig.model_validate(raw).model_dump(exclude_none=True)
    except ValidationError as exc:
        details = [{"field": ".".join(str(part) for part in err["loc"]), "message": err["msg"]}
                   for err in exc.errors()]
        raise _invalid("Policy values are invalid", details) from exc
    errors = registry.validate_policy({**DEFAULTS, **config})
    if errors:
        raise InvalidPolicy("Policy references invalid modules or capabilities", errors)
    return config


def validate_effective(config: dict) -> None:
    """Used for stored and legacy policies before they are evaluated."""
    errors = registry.validate_policy(config)
    if errors:
        raise InvalidPolicy("Stored policy is invalid", errors)


def add_version(repo: Repo, policy: Policy, config: dict, user_id) -> PolicyVersion:
    number = len(repo.all(PolicyVersion, PolicyVersion.policy_id == policy.id)) + 1
    return repo.add(PolicyVersion, policy_id=policy.id, version=number, config=config,
                    checksum=sha256_json(config), created_by=user_id)


def latest(repo: Repo, policy_id) -> PolicyVersion | None:
    versions = repo.all(PolicyVersion, PolicyVersion.policy_id == policy_id, order=PolicyVersion.version)
    return versions[-1] if versions else None


def effective(repo: Repo, region: str) -> dict:
    policies = repo.all(Policy, Policy.region == region, Policy.active.is_(True))
    version = latest(repo, policies[-1].id) if policies else None
    return {"config": load_config(region, version.config if version else None),
            "version": f"{version.policy_id}@{version.version}" if version else "built-in",
            "policy_id": str(version.policy_id) if version else None}
