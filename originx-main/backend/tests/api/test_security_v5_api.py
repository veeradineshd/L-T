"""V5 policy API regression: invalid policies, reasons, weakening, audit detail, roles, and integrity fields."""
import uuid
import pytest
from app.database.connection import new_session
from app.database.models import AuditLog
from tests.api.test_flow import analyse, upload
from tests.conftest import image_bytes, make_user

API = "/api/v1"

WEAKER_GENERATOR_ONLY = ("mandatory_modules: [generator_detection]\n"
                         "mandatory_capabilities:\n"
                         "  generator_detection: [image_ai_classifier, video_frame_ai_classifier, "
                         "audio_ai_classifier, document_ai_content_analysis]\n")


def create_policy(client, headers, yaml_text, name, region="us", reason=None):
    body = {"name": name, "region": region, "config_yaml": yaml_text}
    if reason is not None:
        body["reason"] = reason
    return client.post(f"{API}/policies", headers=headers, json=body)


def audit(action, target_id):
    db = new_session()
    try:
        return (db.query(AuditLog).filter(AuditLog.action == action, AuditLog.target_id == str(target_id))
                .order_by(AuditLog.created_at.desc()).first())
    finally:
        db.close()


@pytest.fixture
def org_admin(client, admin):
    headers, org_id = admin
    return headers, org_id


def test_invalid_policy_is_rejected_with_422_and_not_persisted(client, org_admin):
    headers, _ = org_admin
    name = f"invalid-{uuid.uuid4().hex[:6]}"
    yaml_text = "mandatory_modules: [metadata_forensics]\nmandatory_capabilities:\n  metadata_forensics: [made_up_check]\n"
    res = create_policy(client, headers, yaml_text, name, region="eu")
    assert res.status_code == 422, res.text
    detail = res.json()["error"]["details"][0]
    assert detail["module"] == "metadata_forensics" and detail["value"] == "made_up_check"
    listed = client.get(f"{API}/policies?region=eu", headers=headers).json()["data"]
    assert name not in {p["name"] for p in listed}


def test_update_without_a_reason_is_rejected(client, org_admin):
    headers, _ = org_admin
    name = f"reasonless-{uuid.uuid4().hex[:6]}"
    assert create_policy(client, headers, "block_similarity: 0.9\n", name).status_code == 201
    res = create_policy(client, headers, "block_similarity: 0.85\n", name)
    assert res.status_code == 422


def test_weakening_without_a_reason_is_rejected(client, org_admin):
    headers, _ = org_admin
    name = f"weak-noreason-{uuid.uuid4().hex[:6]}"
    res = create_policy(client, headers, WEAKER_GENERATOR_ONLY, name, region="us")
    assert res.status_code == 422
    assert "reason" in res.json()["error"]["message"].lower()


def test_weakening_with_a_reason_is_recorded_with_removed_items(client, org_admin):
    headers, _ = org_admin
    name = f"weak-reason-{uuid.uuid4().hex[:6]}"
    res = create_policy(client, headers, WEAKER_GENERATOR_ONLY, name, region="us", reason="pilot scope")
    assert res.status_code == 201, res.text
    policy_id = res.json()["data"]["id"]
    entry = audit("policy.versioned", policy_id)
    details = entry.details
    assert details["compared_against"] == "regional_defaults"
    assert details["weakens_defaults"] is True
    assert "mandatory_modules" in details["weakened"]
    assert set(details["removed_modules"]) >= {"metadata_forensics", "rights_radar", "identity_consent"}
    assert details["reason"] == "pilot scope" and details["administrator_id"]
    assert details["new_effective_config"] and details["new_effective_checksum"]
    assert details["recorded_at"]


def test_weakening_by_a_non_administrator_is_forbidden(client, org_admin):
    _, org_id = org_admin
    analyst_headers, _ = make_user(org_id, "analyst")
    name = f"weak-analyst-{uuid.uuid4().hex[:6]}"
    res = create_policy(client, analyst_headers, WEAKER_GENERATOR_ONLY, name, region="us", reason="try")
    assert res.status_code == 403


def test_a_stronger_first_policy_is_accepted_without_a_reason(client, org_admin):
    headers, _ = org_admin
    name = f"stronger-{uuid.uuid4().hex[:6]}"
    res = create_policy(client, headers, "block_similarity: 0.8\nmax_ai_likelihood: 0.6\n", name, region="us")
    assert res.status_code == 201, res.text
    assert res.json()["data"]["weakened"] == []


def test_replacing_a_mandatory_capability_with_another_requires_a_reason(client, org_admin):
    headers, _ = org_admin
    name = f"replace-{uuid.uuid4().hex[:6]}"
    first = create_policy(client, headers, "require_ai_detection: true\n", name, region="us", reason="baseline")
    assert first.status_code == 201, first.text
    swapped = ("mandatory_modules: [generator_detection, metadata_forensics, rights_radar, identity_consent]\n"
               "mandatory_capabilities:\n"
               "  generator_detection: [image_ai_classifier, video_frame_ai_classifier, audio_ai_classifier, "
               "document_ai_content_analysis]\n"
               "  metadata_forensics: [exif_checks, timestamp_checks]\n"
               "  rights_radar: [exact_hash]\n")
    assert create_policy(client, headers, swapped, name, region="us").status_code == 422
    res = create_policy(client, headers, swapped, name, region="us", reason="swap rights check")
    assert res.status_code == 201, res.text
    entry = audit("policy.versioned", res.json()["data"]["id"])
    assert entry.details["removed_capabilities"] == {"rights_radar": ["perceptual_hash"]}
    assert entry.details["previous_checksum"] and entry.details["checksum"]


def test_dry_run_rejects_an_unknown_media_kind(client, org_admin):
    headers, _ = org_admin
    name = f"dry-{uuid.uuid4().hex[:6]}"
    created = create_policy(client, headers, "block_similarity: 0.9\n", name, region="us").json()["data"]["id"]
    res = client.post(f"{API}/policies/{created}/evaluate", headers=headers,
                      json={"facts": {"media_kind": "hologram"}})
    assert res.status_code == 422


def test_dry_run_ignores_caller_supplied_applicability(client, org_admin):
    """A caller cannot make a mandatory check pass by supplying its own applicability or state map."""
    headers, _ = org_admin
    name = f"dry-facts-{uuid.uuid4().hex[:6]}"
    created = create_policy(client, headers, "block_similarity: 0.9\n", name, region="us").json()["data"]["id"]
    res = client.post(f"{API}/policies/{created}/evaluate", headers=headers, json={"facts": {
        "media_kind": "image", "modules": {"metadata_forensics": "completed"},
        "capabilities_attempted": {"metadata_forensics": []}, "capabilities_completed": {"metadata_forensics": []},
        "applicable": {}, "capability_states": {"metadata_forensics": {"exif_checks": "not_applicable"}}}})
    assert res.status_code == 200, res.text
    flags = {f["policy_id"]: f for f in res.json()["data"]["flags"]}
    assert "MODULE-001" in flags and flags["MODULE-001"]["module"] == "metadata_forensics"


def test_signed_evidence_separates_policy_integrity_fields(client, org_admin):
    headers, _ = org_admin
    asset = upload(client, headers, image_bytes(41)).json()["data"]["id"]
    job = analyse(client, headers, asset)
    bundle = client.get(f"{API}/evidence/{job}", headers=headers).json()["data"]["bundle"]
    integrity = bundle["policy_integrity"]
    for key in ("policy_config_checksum", "local_rego_bundle_checksum", "remote_rego_bundle_checksum",
                "rego_bundle_verified", "opa_execution_mode", "opa_version", "evaluated_at", "policy_version",
                "integrity_complete"):
        assert key in integrity
    assert integrity["remote_rego_bundle_checksum"] is None
    assert integrity["rego_bundle_verified"] == integrity["integrity_complete"]


def test_another_organisation_cannot_read_evidence(client, org_admin):
    headers, _ = org_admin
    asset = upload(client, headers, image_bytes(57)).json()["data"]["id"]
    job = analyse(client, headers, asset)
    outsider, _ = make_user(None, "administrator")
    res = client.get(f"{API}/evidence/{job}", headers=outsider)
    assert res.status_code in (403, 404), res.text


@pytest.mark.parametrize("yaml_text", [
    "mandatory_modules: null\nmandatory_capabilities:\n  rights_radar: [exact_hash]\n",
    "block_similarity: '0.9'\n",
    "block_similarity: .nan\n",
    "require_consent: 'false'\n",
    "mandatory_capabilities:\n  rights_radar: [made_up]\n",
    "mandatory_capabilities:\n  rights_radar: []\n",
    "mandatory_modules: [rights_radar]\nmandatory_capabilities:\n  rights_radar: [[exact_hash]]\n",
    "unknown_key: 1\n",
    "- not\n- a mapping\n",
])
def test_malformed_policy_create_is_422_and_never_persisted(client, org_admin, yaml_text):
    headers, _ = org_admin
    name = f"malformed-{uuid.uuid4().hex[:6]}"
    res = create_policy(client, headers, yaml_text, name, region="us")
    assert res.status_code == 422, res.text
    assert res.json()["success"] is False and res.json()["error"]["details"]
    listed = client.get(f"{API}/policies?region=us", headers=headers).json()["data"]
    assert name not in {p["name"] for p in listed}
