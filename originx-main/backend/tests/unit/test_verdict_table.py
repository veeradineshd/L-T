"""One assertion per row of the V4 verdict table. Each row is checked where the decision is actually made."""
import pydantic
import pytest
from app.modules.base import ModuleOutput
from app.services.analysis_service import decide
from tests.unit.test_verdicts import all_completed, finding


def test_unknown_module_status_cannot_pass_the_module_model():
    with pytest.raises(pydantic.ValidationError):
        ModuleOutput(module="m", status="mostly_fine")


def test_unknown_module_status_in_decision_is_flag_never_go():
    outputs = all_completed()
    outputs["metadata_forensics"]["status"] = "mostly_fine"
    v = decide(outputs)
    assert v["verdict"] == "FLAG" and "SYSTEM-STATUS" in v["policy_ids"]


def test_all_configured_requirements_pass_is_go():
    assert decide(all_completed())["verdict"] == "GO"


def test_policy_blocking_trigger_is_block_even_with_failed_modules():
    outputs = all_completed([finding("RIGHTS-001", "block")])
    outputs["rights_radar"]["status"] = "failed"
    assert decide(outputs)["verdict"] == "BLOCK"


def test_policy_not_evaluated_is_flag():
    outputs = all_completed(policy_status="unavailable")
    assert decide(outputs)["verdict"] == "FLAG"


def test_policy_failed_because_configuration_is_invalid_is_flag():
    outputs = all_completed(policy_status="failed")
    assert decide(outputs)["verdict"] == "FLAG"


def test_missing_module_output_is_flag():
    outputs = all_completed()
    del outputs["identity_consent"]
    assert decide(outputs)["verdict"] == "FLAG"


def test_demo_output_is_flag_never_go():
    outputs = all_completed()
    outputs["generator_detection"]["status"] = "demo"
    assert decide(outputs)["verdict"] == "FLAG"


def test_optional_gap_is_disclosed_and_does_not_turn_go_into_flag():
    outputs = all_completed()
    outputs["adversarial_robustness"]["status"] = "partial"
    outputs["adversarial_robustness"]["capabilities_unavailable"] = ["detector_output_stability"]
    v = decide(outputs)
    assert v["verdict"] == "GO" and "adversarial_robustness" in v["not_assessed"]
    assert v["capability_gaps"]["adversarial_robustness"] == ["detector_output_stability"]


def test_block_outranks_flag_in_the_same_decision():
    outputs = all_completed([finding("AI-001", "flag"), finding("CONSENT-001", "block")])
    assert decide(outputs)["verdict"] == "BLOCK"
