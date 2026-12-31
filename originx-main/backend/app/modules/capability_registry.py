"""Single source of truth for modules and capabilities.

Used by: policy creation, update and dry-run validation; policy evaluation; analysis verdicts; module
capability validation; tests and documentation. Do not keep separate capability lists elsewhere.

A capability is satisfied for a mandatory check only when it was registered for the module, is applicable to the
media kind, was attempted, and completed. Applicability is the only way a capability counts as not required, and
that is decided here, never by a module leaving a capability out of its output.
"""
from dataclasses import dataclass

IMAGE, VIDEO, AUDIO, DOCUMENT = "image", "video", "audio", "document"
MEDIA_KINDS = (IMAGE, VIDEO, AUDIO, DOCUMENT)
VISUAL = (IMAGE, VIDEO)
AV = (IMAGE, VIDEO, AUDIO)


@dataclass(frozen=True)
class Capability:
    id: str
    module: str
    description: str
    media: tuple[str, ...]          # media kinds this capability applies to
    implemented: bool               # an executable method exists in this version
    requires_model: bool            # needs a validated model or external service
    mandatory_eligible: bool        # a policy may require it
    expected_status: str            # what a completed run means
    limitation: str


def _c(id, module, description, media, implemented, requires_model, mandatory_eligible, expected, limitation):
    return Capability(id, module, description, tuple(media), implemented, requires_model, mandatory_eligible,
                      expected, limitation)


CAPABILITIES: tuple[Capability, ...] = (
    # 1. generator_detection
    _c("metadata_tags", "generator_detection", "Generative-tool names in metadata tags", MEDIA_KINDS, True, False, False,
       "completed when tags were read", "Metadata can be edited; tags are indicators only."),
    _c("spectral_analysis", "generator_detection", "High-frequency energy or spectral flatness statistics", AV, True,
       False, False, "completed when statistics were computed", "Statistics are not a generator classification."),
    _c("image_ai_classifier", "generator_detection", "Validated image AI-generation classifier", (IMAGE,), True, True,
       True, "completed only when a configured classifier executed", "No detector weights are bundled."),
    _c("video_frame_ai_classifier", "generator_detection", "Validated frame-level AI-generation classifier", (VIDEO,),
       True, True, True, "completed only when a configured classifier executed on sampled frames",
       "Sampled frames only; no detector weights are bundled."),
    _c("audio_ai_classifier", "generator_detection", "Validated audio AI-generation classifier", (AUDIO,), False, True,
       True, "completed only when a validated audio classifier executed", "No audio detector is implemented."),
    _c("document_ai_content_analysis", "generator_detection", "Validated AI-written text analysis for documents",
       (DOCUMENT,), False, True, True, "completed only when a configured, validated document model executed",
       "No document model adapter is registered. Absence of a detector is not evidence of human authorship."),

    # 2. metadata_forensics
    _c("exif_checks", "metadata_forensics", "EXIF and container tag checks", MEDIA_KINDS, True, False, True,
       "completed when metadata was parsed", "Metadata can be removed or forged."),
    _c("timestamp_checks", "metadata_forensics", "Timestamp ordering and future-date checks", MEDIA_KINDS, True, False,
       True, "completed when timestamp rules ran", "A missing timestamp is recorded, not failed."),
    _c("content_consistency_checks", "metadata_forensics", "EXIF dimensions against decoded pixels", VISUAL, True,
       False, True, "completed when decoded dimensions were available", "Does not prove manipulation."),
    _c("prnu_camera_attribution", "metadata_forensics", "Camera sensor-noise (PRNU) attribution", VISUAL, False, True,
       True, "completed only with a reference fingerprint and a validated method",
       "Never performed in this version: no reference fingerprints are bundled."),

    # 3. synthesis_localization
    _c("ela_signal_analysis", "synthesis_localization", "Error level analysis for compression inconsistency", (IMAGE,),
       True, False, False, "completed when ELA ran", "Anomalies are not proof of synthesis."),
    _c("frame_discontinuity_analysis", "synthesis_localization", "Sampled frame-to-frame discontinuity", (VIDEO,), True,
       False, False, "completed when sampled frames were compared", "Scene cuts also produce discontinuities."),
    _c("audio_spectral_anomaly_analysis", "synthesis_localization", "Audio segment spectral outliers", (AUDIO,), True,
       False, False, "completed when segments were compared", "Ordinary audio variation also produces outliers."),
    _c("ml_segmentation", "synthesis_localization", "Trained segmentation of manipulated regions", VISUAL, False, True,
       True, "completed only with a validated segmentation model", "Not implemented; no adapter is installed."),

    # 4. rights_radar
    _c("exact_hash", "rights_radar", "SHA-256 exact match against the Rights Vault", MEDIA_KINDS, True, False, True,
       "completed when compared", "Exact match only detects identical bytes."),
    _c("perceptual_hash", "rights_radar", "Perceptual hash near-duplicate match", VISUAL, True, False, True,
       "completed when hashes were compared", "Similarity is not infringement."),
    _c("orb_matching", "rights_radar", "ORB keypoint matching for logo or crop matches", VISUAL, True, False, False,
       "completed when keypoints were matched", "Similarity is not infringement."),
    _c("audio_fingerprint", "rights_radar", "MFCC audio fingerprint comparison", (AUDIO,), True, False, False,
       "completed when fingerprints were compared", "Coarse; similarity is not infringement."),
    _c("semantic_embedding_clip", "rights_radar", "CLIP semantic similarity", VISUAL, False, True, False,
       "completed only with a validated CLIP model", "Not implemented; CLIP_MODEL_PATH is reserved."),
    _c("semantic_embedding_dinov2", "rights_radar", "DINOv2 semantic similarity", VISUAL, False, True, False,
       "completed only with a validated DINOv2 model", "Not implemented; DINO_MODEL_PATH is reserved."),

    # 5. identity_consent
    _c("face_detection", "identity_consent", "Face detection (not recognition)", VISUAL, True, False, False,
       "completed when detection ran", "Detects faces only; does not identify anyone."),
    _c("voice_activity_detection", "identity_consent", "Energy-based voice activity (not speaker recognition)",
       (AUDIO,), True, False, False, "completed when activity was measured",
       "Cannot tell speech from other sound and does not identify speakers."),
    _c("consent_validation", "identity_consent", "Uploader-declared consent validity, scope, expiry and revocation",
       AV, True, False, True, "completed when declared records were checked",
       "A consent record does not prove the person in the media is the consenting person."),
    _c("identity_matching", "identity_consent", "Validated face or voice identity matching", AV, False, True, True,
       "completed only with an installed, validated matcher", "Never performed in this version."),

    # 6. memorization_probe
    _c("reference_similarity_check", "memorization_probe", "Similarity to Rights Vault reference works", MEDIA_KINDS,
       True, False, False, "completed when the Rights Vault comparison ran",
       "A near copy does not show training-data membership."),
    _c("model_training_memorization_analysis", "memorization_probe", "Memorization analysis of a model's training data",
       MEDIA_KINDS, False, True, False, "completed only with a model under test and training-data access",
       "Never performed: no model under test or training-data access."),

    # 7. policy_compliance
    _c("config_validation", "policy_compliance", "Validation of the effective policy against the registry", MEDIA_KINDS,
       True, False, False, "completed when the configuration is valid", "Invalid configuration produces FLAG."),
    _c("config_load", "policy_compliance", "Loading the effective policy configuration", MEDIA_KINDS, True, False,
       False, "completed when configuration loaded", "Built-in defaults apply when no policy is stored."),
    _c("opa_evaluation", "policy_compliance", "Open Policy Agent evaluation of the Rego rules", MEDIA_KINDS, True, True,
       False, "completed only when OPA returned a result", "Without OPA nothing is evaluated; verdict is FLAG."),

    # 8. adversarial_robustness
    _c("fingerprint_stability", "adversarial_robustness", "Perceptual hash stability under transforms", (IMAGE,), True,
       False, False, "completed when transforms were compared", "Stability on one file; not accuracy."),
    _c("detector_output_stability", "adversarial_robustness", "Detector output stability under transforms", (IMAGE,),
       True, True, False, "completed only when a detector was loaded and ran",
       "Not performed without a loaded detector; not a robustness guarantee."),
)

def build_index(capabilities) -> dict[str, Capability]:
    """Index capabilities by id. Duplicate ids and unknown media kinds are rejected at import time."""
    index: dict[str, Capability] = {}
    for cap in capabilities:
        if cap.id in index:
            raise RuntimeError(f"Duplicate capability identifier: {cap.id}")
        if not set(cap.media) <= set(MEDIA_KINDS):
            raise RuntimeError(f"Unknown media kind in capability {cap.id}")
        index[cap.id] = cap
    return index


BY_ID: dict[str, Capability] = build_index(CAPABILITIES)

MODULES: tuple[str, ...] = tuple(dict.fromkeys(c.module for c in CAPABILITIES))


def for_module(module: str) -> tuple[Capability, ...]:
    return tuple(c for c in CAPABILITIES if c.module == module)


def is_registered(module: str, capability: str) -> bool:
    cap = BY_ID.get(capability)
    return cap is not None and cap.module == module


def applicable(module: str, media_kind: str) -> tuple[str, ...]:
    """Capabilities of a module that apply to one media kind. Only these can be required of that media."""
    return tuple(c.id for c in for_module(module) if media_kind in c.media)


SETTING_RULES = {
    "block_similarity": ("threshold", 0.5, 1.0),
    "max_ai_likelihood": ("threshold", 0.0, 1.0),
    "require_ai_disclosure": ("bool",),
    "require_consent": ("bool",),
    "require_ai_detection": ("bool",),
    "require_policy_integrity": ("bool",),
}
LIST_SETTINGS = ("mandatory_modules", "mandatory_capabilities")


def _is_finite_number(value) -> bool:
    import math
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def validate_policy(config: dict) -> list[dict]:
    """Return a list of errors. An empty list means the configuration is valid. Never raises.

    Every field is type-checked before it is used. Booleans are never accepted as numbers, numbers are never accepted as
    booleans, strings are never coerced, NaN and infinity are rejected, and an explicit null is an error, not a default.
    Each error names the field, the offending value where it is safe to show, and the module when one applies.
    """
    from app.modules.registry import PIPELINE
    errors: list[dict] = []
    if not isinstance(config, dict):
        return [{"field": "config", "message": "policy configuration must be a mapping"}]
    pipeline = tuple(name for name, _ in PIPELINE)
    if set(pipeline) != set(MODULES):
        raise RuntimeError("Capability registry and module pipeline disagree on module names")

    for key, rule in SETTING_RULES.items():
        if key not in config:
            continue
        value = config[key]
        if value is None:
            errors.append({"field": key, "message": f"{key} must not be null"})
        elif rule[0] == "bool":
            if not isinstance(value, bool):
                errors.append({"field": key, "message": f"{key} must be true or false"})
        else:
            _, low, high = rule
            if not _is_finite_number(value):
                errors.append({"field": key, "message": f"{key} must be a finite number"})
            elif not low <= value <= high:
                errors.append({"field": key, "message": f"{key} must be between {low} and {high}"})
    for key in LIST_SETTINGS:
        if key in config and config[key] is None:
            errors.append({"field": key, "message":
                           f"{key} must not be null; omit the key to use the default"})

    mandatory = config.get("mandatory_modules")
    if "mandatory_modules" not in config:
        errors.append({"field": "mandatory_modules", "message": "mandatory_modules is required"})
        mandatory = []
    elif mandatory is None:
        mandatory = []  # already reported above as null
    else:
        if not isinstance(mandatory, list) or not mandatory:
            errors.append({"field": "mandatory_modules", "message":
                           "mandatory_modules must be a non-empty list; an empty list would disable every module requirement"})
            mandatory = []
        else:
            for name in mandatory:
                if not isinstance(name, str) or name not in pipeline:
                    errors.append({"field": "mandatory_modules", "value": str(name),
                                   "message": f"Unknown module '{name}'"})
            if len({str(m) for m in mandatory}) != len(mandatory):
                errors.append({"field": "mandatory_modules", "message": "mandatory_modules must not repeat a module"})

    caps = config.get("mandatory_capabilities", {})
    if caps is None:
        caps = {}
    if not isinstance(caps, dict):
        errors.append({"field": "mandatory_capabilities", "message": "mandatory_capabilities must be a mapping"})
        caps = {}
    for module, names in caps.items():
        if not isinstance(module, str) or module not in pipeline:
            errors.append({"field": "mandatory_capabilities", "module": str(module), "message": f"Unknown module '{module}'"})
            continue
        if module not in mandatory:
            errors.append({"field": "mandatory_capabilities", "module": module, "message":
                           f"'{module}' has capability requirements but is not in mandatory_modules, so they would have no effect"})
        if not isinstance(names, list) or not names:
            errors.append({"field": "mandatory_capabilities", "module": module, "message":
                           f"'{module}' has an empty capability list, which would silently disable its requirement; "
                           f"remove the entry to require the whole module instead"})
            continue
        for name in names:
            if not isinstance(name, str):
                errors.append({"field": "mandatory_capabilities", "module": module, "value": str(name),
                               "message": "capability names must be strings"})
                continue
            cap = BY_ID.get(name)
            if cap is None:
                errors.append({"field": "mandatory_capabilities", "module": module, "value": name,
                               "message": f"Unknown capability '{name}'"})
            elif cap.module != module:
                errors.append({"field": "mandatory_capabilities", "module": module, "value": name,
                               "message": f"Capability '{name}' belongs to module '{cap.module}', not '{module}'"})
            elif not cap.mandatory_eligible:
                errors.append({"field": "mandatory_capabilities", "module": module, "value": name,
                               "message": f"Capability '{name}' is not eligible to be mandatory"})
        # Only compare hashable, validated strings. Malformed nested YAML values must produce
        # validation errors, never TypeError from set().
        valid_names = [name for name in names if isinstance(name, str)]
        if len(set(valid_names)) != len(valid_names):
            errors.append({"field": "mandatory_capabilities", "module": module,
                           "message": f"'{module}' lists a capability more than once"})
    return errors


# ---------- Per-capability applicability state (consumed by policies/organisation/base.rego) ----------

APPLICABILITY_STATES = (
    "applicable_and_completed", "applicable_and_unavailable", "applicable_and_partial", "applicable_and_failed",
    "not_applicable", "applicability_unknown", "capability_unregistered",
)
KNOWN_MODULE_STATUSES = ("completed", "partial", "unavailable", "failed", "not_applicable", "demo")


def _identity_matching_not_applicable(media_kind: str, status: str | None, attempted: set,
                                      completed: set, scores: dict) -> bool:
    """Return True only when a completed detector positively reports no identity candidate.

    This conditional exclusion is intentionally narrow. For video, the audio track is not analysed, so a zero-face
    result cannot establish that identity matching is unnecessary. For audio, the current energy-based detector is
    only a screening signal; zero detected activity is the only condition treated as no candidate. Any declaration
    or incomplete detection keeps matching applicable.
    """
    if status != "completed" or not isinstance(scores, dict):
        return False
    if scores.get("consents") or scores.get("declared_identities") or scores.get("identity_candidates"):
        return False
    if media_kind == IMAGE:
        return ("face_detection" in completed and "face_detection" in attempted
                and scores.get("faces_detected") == 0)
    if media_kind == AUDIO:
        value = scores.get("voice_activity_seconds")
        return ("voice_activity_detection" in completed and "voice_activity_detection" in attempted
                and isinstance(value, (int, float)) and not isinstance(value, bool) and value == 0)
    # Video audio tracks are not analysed by this version; do not infer absence from face detection alone.
    return False


def capability_states(module: str, media_kind: str, status: str | None, attempted, completed,
                      scores: dict | None = None) -> dict[str, str]:
    """State of every registered capability of one module, for one media kind.

    - not_applicable: the registry says the capability does not apply, or a supported conditional applicability
      rule establishes that no identity candidate needs matching.
    - applicability_unknown: the media kind is unknown or the module has no output.
    - applicable_and_completed: applicable, attempted, completed, and the module did not fail or become unavailable.
    - applicable_and_failed / _partial / _unavailable: applicable and not completed, with the reason as the state.
    Unknown module statuses never count as completed.
    """
    attempted, completed = set(attempted or []), set(completed or [])
    scores = scores if isinstance(scores, dict) else {}
    out: dict[str, str] = {}
    for cap in for_module(module):
        if media_kind not in MEDIA_KINDS or status is None:
            out[cap.id] = "applicability_unknown"
        elif media_kind not in cap.media:
            out[cap.id] = "not_applicable"
        elif cap.id == "identity_matching" and _identity_matching_not_applicable(
                media_kind, status, attempted, completed, scores):
            out[cap.id] = "not_applicable"
        elif status == "failed":
            out[cap.id] = "applicable_and_failed"
        elif status not in KNOWN_MODULE_STATUSES or status in ("unavailable", "demo"):
            out[cap.id] = "applicable_and_unavailable"
        elif cap.id in completed and cap.id in attempted:
            out[cap.id] = "applicable_and_completed"
        elif status == "partial":
            out[cap.id] = "applicable_and_partial"
        elif cap.id in attempted:
            out[cap.id] = "applicable_and_failed"
        else:
            out[cap.id] = "applicable_and_unavailable"
    return out


def applicability_facts(media_kind: str, modules: dict, attempted: dict, completed: dict,
                        module_scores: dict | None = None) -> dict:
    """Every registry-derived applicability fact for one evaluation and dry run.

    module_scores contains the corresponding backend module scores. It is used only by narrowly defined conditional
    applicability rules; caller-supplied `applicable` or `capability_states` values are never trusted.
    """
    modules = modules if isinstance(modules, dict) else {}
    attempted = attempted if isinstance(attempted, dict) else {}
    completed = completed if isinstance(completed, dict) else {}
    module_scores = module_scores if isinstance(module_scores, dict) else {}
    states = {
        m: capability_states(m, media_kind, modules.get(m), attempted.get(m, []), completed.get(m, []),
                             module_scores.get(m, {}))
        for m in MODULES
    }
    # Derive both maps from the same state objects. This prevents Python/Rego disagreement for conditional rules.
    applicable_map = {m: [cap.id for cap in for_module(m) if states[m][cap.id] != "not_applicable"]
                      for m in MODULES}
    mandatory_map = {m: [cap.id for cap in for_module(m)
                         if cap.mandatory_eligible and states[m][cap.id] != "not_applicable"]
                     for m in MODULES}
    return {
        "media_kind": media_kind,
        "applicability_media_kind": media_kind,
        "registry": {m: [c.id for c in for_module(m)] for m in MODULES},
        "applicable": applicable_map,
        "mandatory_eligible": mandatory_map,
        "capability_states": states,
    }
