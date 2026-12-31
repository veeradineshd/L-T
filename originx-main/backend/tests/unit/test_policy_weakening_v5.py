"""Policy weakening detection on effective configurations (pure comparison, no database)."""
import pytest
from app.modules.policy_compliance import service as pc
from app.services import policy_weakening as pw


def effective(**overrides):
    return {**pc.load_config("india"), **overrides}


GENERATOR_ALL = ["image_ai_classifier", "video_frame_ai_classifier", "audio_ai_classifier",
                 "document_ai_content_analysis"]


def test_unchanged_policy_weakens_nothing():
    base = effective()
    assert pw.compare(base, base)["weakened"] == []


def test_stronger_policy_weakens_nothing():
    old = effective()
    new = effective(block_similarity=0.8, max_ai_likelihood=0.6)
    report = pw.compare(old, new)
    assert report["weakened"] == [] and report["relaxed_settings"] == {}


def test_removing_a_mandatory_module_while_adding_another_is_weakening():
    old = effective(mandatory_modules=["generator_detection", "metadata_forensics"],
                    mandatory_capabilities={"generator_detection": GENERATOR_ALL,
                                            "metadata_forensics": ["exif_checks", "timestamp_checks"]})
    new = effective(mandatory_modules=["generator_detection", "rights_radar"],
                    mandatory_capabilities={"generator_detection": GENERATOR_ALL,
                                            "rights_radar": ["exact_hash", "perceptual_hash"]})
    report = pw.compare(old, new)
    assert "mandatory_modules" in report["weakened"]
    assert report["removed_modules"] == ["metadata_forensics"]


def test_removing_one_capability_while_adding_another_is_weakening():
    old = effective(mandatory_modules=["rights_radar"],
                    mandatory_capabilities={"rights_radar": ["exact_hash", "perceptual_hash"]})
    new = effective(mandatory_modules=["rights_radar"],
                    mandatory_capabilities={"rights_radar": ["exact_hash", "orb_matching"]})
    report = pw.compare(old, new)
    assert report["weakened"] == ["mandatory_capabilities.rights_radar"]
    assert report["removed_capabilities"] == {"rights_radar": ["perceptual_hash"]}


def test_disabling_ai_detection_is_weakening():
    report = pw.compare(effective(require_ai_detection=True), effective(require_ai_detection=False))
    assert report["weakened"] == ["require_ai_detection"]
    assert report["relaxed_settings"] == {"require_ai_detection": {"from": True, "to": False}}


def test_relaxing_document_ai_analysis_is_weakening_and_labelled():
    old = effective(mandatory_capabilities={"generator_detection": GENERATOR_ALL,
                                            "metadata_forensics": ["exif_checks", "timestamp_checks"],
                                            "rights_radar": ["exact_hash", "perceptual_hash"]})
    new_caps = {**old["mandatory_capabilities"],
                "generator_detection": [c for c in GENERATOR_ALL if c != "document_ai_content_analysis"]}
    report = pw.compare(old, effective(mandatory_capabilities=new_caps))
    assert "mandatory_capabilities.generator_detection" in report["weakened"]
    assert report["removed_capabilities"]["generator_detection"] == ["document_ai_content_analysis"]
    assert report["capability_labels"]["document_ai_content_analysis"] == "document AI analysis"


def test_relaxing_identity_matching_is_weakening_and_labelled():
    old = effective(mandatory_capabilities={"identity_consent": ["consent_validation", "identity_matching"],
                                            "generator_detection": GENERATOR_ALL,
                                            "metadata_forensics": ["exif_checks", "timestamp_checks"],
                                            "rights_radar": ["exact_hash", "perceptual_hash"]})
    new = effective(mandatory_capabilities={**old["mandatory_capabilities"],
                                            "identity_consent": ["consent_validation"]})
    report = pw.compare(old, new)
    assert "mandatory_capabilities.identity_consent" in report["weakened"]
    assert report["capability_labels"]["identity_matching"] == "identity matching"


def test_relaxing_a_threshold_is_weakening():
    report = pw.compare(effective(max_ai_likelihood=0.8), effective(max_ai_likelihood=0.95))
    assert report["weakened"] == ["max_ai_likelihood"]


def test_narrowing_a_whole_module_requirement_to_a_subset_is_weakening():
    old = effective(mandatory_capabilities={"generator_detection": GENERATOR_ALL,
                                            "metadata_forensics": ["exif_checks", "timestamp_checks"],
                                            "rights_radar": ["exact_hash", "perceptual_hash"]})
    base_modules = old["mandatory_modules"]
    old_whole = {**old, "mandatory_modules": base_modules,
                 "mandatory_capabilities": {k: v for k, v in old["mandatory_capabilities"].items()
                                            if k != "identity_consent"}}
    new_partial = {**old_whole, "mandatory_capabilities": {**old_whole["mandatory_capabilities"],
                                                           "identity_consent": ["consent_validation"]}}
    report = pw.compare(old_whole, new_partial)
    assert "mandatory_capabilities.identity_consent" in report["weakened"]


def test_moving_from_a_subset_to_the_whole_module_is_stricter_not_weakening():
    old = effective(mandatory_capabilities={"generator_detection": GENERATOR_ALL,
                                            "metadata_forensics": ["exif_checks"],
                                            "rights_radar": ["exact_hash", "perceptual_hash"]})
    without = {k: v for k, v in old["mandatory_capabilities"].items() if k != "metadata_forensics"}
    report = pw.compare(old, effective(mandatory_capabilities=without))
    assert "mandatory_capabilities.metadata_forensics" not in report["weakened"]


def test_first_policy_weaker_than_defaults_is_detected():
    defaults = pc.load_config("india")
    weaker = effective(mandatory_modules=["generator_detection"],
                       mandatory_capabilities={"generator_detection": GENERATOR_ALL})
    report = pw.compare(defaults, weaker)
    assert "mandatory_modules" in report["weakened"]
    assert set(report["removed_modules"]) == {"metadata_forensics", "rights_radar", "identity_consent"}


def test_first_policy_that_preserves_defaults_is_not_weakening():
    defaults = pc.load_config("india")
    assert pw.compare(defaults, effective(require_ai_detection=True))["weakened"] == []


def test_unknown_settings_are_recorded_as_changes_not_weakenings():
    report = pw.compare(effective(), effective(custom_note="x"))
    assert report["weakened"] == []
    assert report["other_changes"]["custom_note"] == {"from": None, "to": "x"}


@pytest.mark.parametrize("old_caps,new_caps,expected", [
    ({"rights_radar": ["exact_hash"]}, {"rights_radar": ["exact_hash"]}, []),
    ({"rights_radar": ["exact_hash"]}, {"rights_radar": ["exact_hash", "perceptual_hash"]}, []),
    ({"rights_radar": ["exact_hash"]}, {"rights_radar": ["perceptual_hash"]},
     ["mandatory_capabilities.rights_radar"]),
])
def test_capability_list_changes(old_caps, new_caps, expected):
    old = effective(mandatory_capabilities={**pc.DEFAULTS["mandatory_capabilities"], **old_caps})
    new = effective(mandatory_capabilities={**pc.DEFAULTS["mandatory_capabilities"], **new_caps})
    assert pw.compare(old, new)["weakened"] == expected
