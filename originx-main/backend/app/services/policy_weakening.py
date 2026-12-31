"""Detects when a policy change relaxes a mandatory requirement.

Both sides are effective configurations: the built-in defaults merged with the regional file and the stored override,
exactly as the evaluator merges them. Comparing raw submitted YAML would miss relaxations hidden by defaults.

Rules
- Removing a module from mandatory_modules weakens it, however many other modules are added.
- Removing a capability from a module's mandatory list weakens it. Adding a different capability does not cancel that.
- Narrowing a module from a whole-module requirement to a listed subset weakens it, because a listed subset accepts a
  partially completed module when its listed capabilities pass.
- Changing a whole-module requirement to a listed subset in the other direction is stricter, not weaker.
- A boolean requirement switched from true to false weakens it.
- A threshold that makes detection more permissive weakens it: a higher block_similarity or max_ai_likelihood.
- Any other change is recorded as a change, not as a weakening, so reviewers can see it.
"""
from app.utils.hashing import sha256_json

BOOLEAN_REQUIREMENTS = ("require_ai_detection", "require_consent", "require_ai_disclosure", "require_policy_integrity")
THRESHOLDS_HIGHER_IS_LOOSER = ("block_similarity", "max_ai_likelihood")
HANDLED = set(BOOLEAN_REQUIREMENTS) | set(THRESHOLDS_HIGHER_IS_LOOSER) | {"mandatory_modules", "mandatory_capabilities"}

# Human labels for capabilities whose removal is easy to miss in an audit trail.
CAPABILITY_LABELS = {
    "document_ai_content_analysis": "document AI analysis",
    "identity_matching": "identity matching",
    "image_ai_classifier": "image AI classifier",
    "video_frame_ai_classifier": "video frame AI classifier",
    "audio_ai_classifier": "audio AI classifier",
    "perceptual_hash": "perceptual hash rights matching",
    "exact_hash": "exact hash rights matching",
}


def _names(value) -> list[str]:
    return list(value) if isinstance(value, list) else []


def compare(old: dict, new: dict) -> dict:
    """Compare two effective configurations. Pure function; the caller decides what to do with the report."""
    old_mods, new_mods = set(_names(old.get("mandatory_modules"))), set(_names(new.get("mandatory_modules")))
    old_caps = old.get("mandatory_capabilities") or {}
    new_caps = new.get("mandatory_capabilities") or {}
    weakened: list[str] = []
    removed_modules = sorted(old_mods - new_mods)
    removed_capabilities: dict[str, list[str]] = {}
    relaxed_requirements: list[str] = []
    labels: dict[str, str] = {}

    if removed_modules:
        weakened.append("mandatory_modules")

    for module in sorted(old_mods):
        before = old_caps.get(module)
        if module not in new_mods:
            continue  # the whole module was removed; recorded in removed_modules
        after = new_caps.get(module)
        if before is None and after is not None:
            weakened.append(f"mandatory_capabilities.{module}")
            relaxed_requirements.append(f"{module}: whole-module requirement narrowed to listed capabilities")
        elif isinstance(before, list) and isinstance(after, list):
            # A move to a whole-module requirement (after is None) is stricter and is not a removal.
            gone = [c for c in before if c not in after]
            if gone:
                removed_capabilities[module] = gone
                weakened.append(f"mandatory_capabilities.{module}")
                for cap in gone:
                    if cap in CAPABILITY_LABELS:
                        labels[cap] = CAPABILITY_LABELS[cap]

    relaxed_settings: dict[str, dict] = {}
    for key in BOOLEAN_REQUIREMENTS:
        was, now = old.get(key, True), new.get(key, True)
        if was and not now:
            weakened.append(key)
            relaxed_settings[key] = {"from": was, "to": now}
    for key in THRESHOLDS_HIGHER_IS_LOOSER:
        was, now = old.get(key), new.get(key)
        if isinstance(was, (int, float)) and isinstance(now, (int, float)) and now > was:
            weakened.append(key)
            relaxed_settings[key] = {"from": was, "to": now}

    other_changes = {}
    for key in sorted((set(old) | set(new)) - HANDLED):
        if old.get(key) != new.get(key):
            other_changes[key] = {"from": old.get(key), "to": new.get(key)}

    return {
        "weakened": sorted(set(weakened)),
        "removed_modules": removed_modules,
        "removed_capabilities": removed_capabilities,
        "relaxed_requirements": relaxed_requirements,
        "relaxed_settings": relaxed_settings,
        "capability_labels": labels,
        "other_changes": other_changes,
    }


def weakened_names(old: dict, new: dict) -> list[str]:
    return compare(old, new)["weakened"]


def checksum(effective: dict) -> str:
    return sha256_json(effective)
