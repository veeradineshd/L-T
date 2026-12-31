"""Central capability registry: completeness, consistency with the pipeline, and rejection of invalid entries."""
from dataclasses import replace
import pytest
from app.modules import capability_registry as reg
from app.modules.base import ModuleInput
from app.modules.registry import PIPELINE
from app.modules.policy_compliance import service as pc
from tests.unit.test_capabilities import run, samples  # noqa: F401  (fixture reuse)

PIPELINE_NAMES = tuple(name for name, _ in PIPELINE)


def test_registry_covers_exactly_the_eight_pipeline_modules():
    assert set(reg.MODULES) == set(PIPELINE_NAMES) and len(reg.MODULES) == 8


@pytest.mark.parametrize("module", PIPELINE_NAMES)
def test_every_module_has_registered_capabilities(module):
    assert reg.for_module(module), f"{module} has no registered capabilities"


def test_duplicate_capability_identifiers_are_rejected():
    dup = reg.CAPABILITIES[0]
    with pytest.raises(RuntimeError, match="Duplicate capability identifier"):
        reg.build_index(reg.CAPABILITIES + (dup,))


def test_unknown_media_kind_in_registry_is_rejected():
    bad = replace(reg.CAPABILITIES[0], media=("spreadsheet",))
    with pytest.raises(RuntimeError, match="Unknown media kind"):
        reg.build_index((bad,))


def test_every_capability_attempted_by_a_module_is_registered_for_that_module(samples, tmp_path):
    """Consistency: no module emits a capability name that the registry does not define for it."""
    for kind in ("image", "video", "audio", "document"):
        path, k = samples[kind]
        outputs = run(path, k, tmp_path)
        for module, out in outputs.items():
            for cap in out["capabilities_attempted"]:
                assert reg.is_registered(module, cap), f"{module} emitted unregistered capability {cap} for {kind}"


def test_applicability_is_media_specific():
    assert "image_ai_classifier" in reg.applicable("generator_detection", "image")
    assert "image_ai_classifier" not in reg.applicable("generator_detection", "document")
    assert "document_ai_content_analysis" in reg.applicable("generator_detection", "document")
    assert "audio_ai_classifier" not in reg.applicable("generator_detection", "image")


def test_capability_names_are_unique_across_modules():
    ids = [c.id for c in reg.CAPABILITIES]
    assert len(ids) == len(set(ids))


# ---------- validate_policy: every invalid entry is named, nothing is silently ignored ----------

def base(**extra):
    return {**pc.DEFAULTS, **extra}


def test_valid_default_policy_has_no_errors():
    assert reg.validate_policy(pc.DEFAULTS) == []


def test_unknown_module_is_rejected():
    errors = reg.validate_policy(base(mandatory_modules=["generator_detection", "made_up_module"]))
    assert any(e.get("value") == "made_up_module" for e in errors)


def test_unknown_capability_is_rejected_and_named():
    cfg = base(mandatory_capabilities={"metadata_forensics": ["made_up_capability"]})
    errors = reg.validate_policy(cfg)
    assert any(e.get("value") == "made_up_capability" and e.get("module") == "metadata_forensics" for e in errors)


def test_capability_assigned_to_wrong_module_is_rejected():
    cfg = base(mandatory_capabilities={"metadata_forensics": ["exact_hash"]},
               mandatory_modules=["generator_detection", "metadata_forensics", "rights_radar", "identity_consent"])
    errors = reg.validate_policy(cfg)
    assert any("belongs to module 'rights_radar'" in e["message"] for e in errors)


def test_empty_capability_list_is_rejected_not_silently_disabling():
    cfg = base(mandatory_capabilities={"metadata_forensics": []})
    assert any("empty capability list" in e["message"] for e in reg.validate_policy(cfg))


def test_empty_mandatory_modules_is_rejected():
    assert any("non-empty" in e["message"] for e in reg.validate_policy(base(mandatory_modules=[])))


def test_capabilities_without_mandatory_module_are_rejected_as_ineffective():
    cfg = base(mandatory_modules=["rights_radar", "identity_consent"],
               mandatory_capabilities={"metadata_forensics": ["exif_checks"]})
    assert any("would have no effect" in e["message"] for e in reg.validate_policy(cfg))


def test_ineligible_capability_is_rejected(monkeypatch):
    locked = tuple(replace(c, mandatory_eligible=False) if c.id == "exif_checks" else c for c in reg.CAPABILITIES)
    monkeypatch.setattr(reg, "BY_ID", reg.build_index(locked))
    cfg = base(mandatory_capabilities={"metadata_forensics": ["exif_checks"]})
    assert any("not eligible" in e["message"] for e in reg.validate_policy(cfg))


def test_parse_config_raises_invalid_policy_with_details():
    from app.core.exceptions import InvalidPolicy
    from app.services import policy_service
    yaml_text = "mandatory_modules: [metadata_forensics]\nmandatory_capabilities:\n  metadata_forensics: [made_up]\n"
    with pytest.raises(InvalidPolicy) as exc:
        policy_service.parse_config(yaml_text)
    assert exc.value.status == 422 and exc.value.code == "invalid_policy"
    assert any(e.get("value") == "made_up" for e in exc.value.details)


def test_parse_config_accepts_a_valid_policy():
    from app.services import policy_service
    cfg = policy_service.parse_config("block_similarity: 0.85\n")
    assert cfg == {"block_similarity": 0.85}


def test_nested_unhashable_capability_entry_returns_validation_error_not_type_error():
    cfg = base(mandatory_capabilities={"rights_radar": [["exact_hash"]]})
    errors = reg.validate_policy(cfg)
    assert any(e.get("field") == "mandatory_capabilities" and "strings" in e.get("message", "")
               for e in errors)


def test_identity_matching_is_not_applicable_after_completed_negative_image_screen():
    states = reg.applicability_facts(
        "image", {"identity_consent": "completed"},
        {"identity_consent": ["face_detection", "consent_validation"]},
        {"identity_consent": ["face_detection", "consent_validation"]},
        {"identity_consent": {"faces_detected": 0, "consents": []}},
    )
    assert states["capability_states"]["identity_consent"]["identity_matching"] == "not_applicable"
    assert "identity_matching" not in states["mandatory_eligible"]["identity_consent"]


def test_identity_matching_remains_required_when_face_is_detected():
    states = reg.applicability_facts(
        "image", {"identity_consent": "partial"},
        {"identity_consent": ["face_detection", "consent_validation"]},
        {"identity_consent": ["face_detection", "consent_validation"]},
        {"identity_consent": {"faces_detected": 1, "consents": []}},
    )
    assert states["capability_states"]["identity_consent"]["identity_matching"] == "applicable_and_partial"
    assert "identity_matching" in states["mandatory_eligible"]["identity_consent"]


def test_identity_matching_is_not_inferred_not_applicable_for_unanalysed_video_audio():
    states = reg.applicability_facts(
        "video", {"identity_consent": "completed"},
        {"identity_consent": ["face_detection", "consent_validation"]},
        {"identity_consent": ["face_detection", "consent_validation"]},
        {"identity_consent": {"faces_detected": 0, "consents": []}},
    )
    assert states["capability_states"]["identity_consent"]["identity_matching"] == "applicable_and_unavailable"


def test_identity_matching_is_not_applicable_after_completed_negative_audio_screen():
    states = reg.applicability_facts(
        "audio", {"identity_consent": "completed"},
        {"identity_consent": ["voice_activity_detection", "consent_validation"]},
        {"identity_consent": ["voice_activity_detection", "consent_validation"]},
        {"identity_consent": {"voice_activity_seconds": 0.0, "consents": []}},
    )
    assert states["capability_states"]["identity_consent"]["identity_matching"] == "not_applicable"


def test_declared_identity_keeps_matching_required_after_negative_image_screen():
    states = reg.applicability_facts(
        "image", {"identity_consent": "completed"},
        {"identity_consent": ["face_detection", "consent_validation"]},
        {"identity_consent": ["face_detection", "consent_validation"]},
        {"identity_consent": {"faces_detected": 0, "consents": [{"consent_id": "declared-1"}]}},
    )
    assert states["capability_states"]["identity_consent"]["identity_matching"] == "applicable_and_unavailable"
