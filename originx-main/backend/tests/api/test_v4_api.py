"""V4 API behaviour: policy validation and audit, legacy invalid policies, publication gate and roles, review
independence, and cross-organisation isolation. Uses the real database session, the real pipeline and the real OPA."""
import shutil
import uuid
import pytest
from sqlalchemy import update
from app.database.connection import new_session
from app.database.models import AuditLog, Policy, PolicyVersion
from tests.api.test_flow import analyse, results, upload
from tests.conftest import image_bytes, make_user

API = "/api/v1"
requires_opa = pytest.mark.skipif(shutil.which("opa") is None, reason="opa binary not installed")


def create_policy(client, headers, yaml_text, name, region="eu", reason=None):
    body = {"name": name, "region": region, "config_yaml": yaml_text}
    if reason is not None:
        body["reason"] = reason
    return client.post(f"{API}/policies", headers=headers, json=body)


# ---------- policy validation ----------

def test_invalid_capability_is_rejected_with_module_and_name(client, admin):
    headers, _ = admin
    res = create_policy(client, headers, "mandatory_modules: [metadata_forensics]\n"
                        "mandatory_capabilities:\n  metadata_forensics: [made_up_capability]\n", "bad-cap")
    assert res.status_code == 422, res.text
    err = res.json()["error"]
    assert err["code"] == "invalid_policy"
    assert any(d.get("value") == "made_up_capability" and d.get("module") == "metadata_forensics"
               for d in err["details"])


def test_capability_for_wrong_module_is_rejected(client, admin):
    headers, _ = admin
    res = create_policy(client, headers, "mandatory_modules: [metadata_forensics, rights_radar]\n"
                        "mandatory_capabilities:\n  metadata_forensics: [exact_hash]\n", "wrong-module")
    assert res.status_code == 422 and "belongs to module 'rights_radar'" in str(res.json()["error"]["details"])


def test_empty_capability_list_is_rejected(client, admin):
    headers, _ = admin
    res = create_policy(client, headers, "mandatory_capabilities:\n  metadata_forensics: []\n", "empty-list")
    assert res.status_code == 422


def test_removing_a_module_but_leaving_its_requirement_is_rejected(client, admin):
    headers, _ = admin
    res = create_policy(client, headers, "mandatory_modules: [rights_radar]\n", "drop-generator")
    assert res.status_code == 422, res.text
    assert any("generator_detection" in str(d) for d in res.json()["error"]["details"])


def test_ordinary_roles_cannot_create_or_change_policies(client, admin):
    _, org = admin
    for role in ("analyst", "reviewer", "publisher"):
        headers, _ = make_user(org, role)
        res = create_policy(client, headers, "block_similarity: 0.85\n", f"by-{role}")
        assert res.status_code == 403, (role, res.text)


def test_new_version_requires_a_reason_and_audit_records_old_and_new(client, admin):
    headers, _ = admin
    name = f"audited-{uuid.uuid4().hex[:6]}"
    first = create_policy(client, headers, "block_similarity: 0.9\n", name, region="us")
    assert first.status_code == 201, first.text
    assert create_policy(client, headers, "block_similarity: 0.8\n", name, region="us").status_code == 422
    second = create_policy(client, headers, "block_similarity: 0.8\n", name, region="us", reason="tighten threshold")
    assert second.status_code == 201, second.text
    db = new_session()
    try:
        logs = db.query(AuditLog).filter(AuditLog.action == "policy.versioned", AuditLog.target_id == first.json()
                                         ["data"]["id"]).order_by(AuditLog.created_at).all()
        details = logs[-1].details
        assert details["reason"] == "tighten threshold"
        assert details["previous_config"] == {"block_similarity": 0.9}
        assert details["new_config"] == {"block_similarity": 0.8}
        assert details["previous_version"] == 1 and details["version"] == 2
        assert details["previous_checksum"] and details["checksum"] != details["previous_checksum"]
        assert logs[-1].created_at is not None and logs[-1].actor_id is not None
    finally:
        db.close()


def test_weakening_a_mandatory_setting_is_flagged_in_the_audit_entry(client, admin):
    headers, _ = admin
    name = f"weaken-{uuid.uuid4().hex[:6]}"
    created = create_policy(client, headers, "block_similarity: 0.9\n", name, region="us").json()["data"]["id"]
    res = create_policy(client, headers, "require_ai_detection: false\n", name, region="us", reason="pilot only")
    assert res.status_code == 201, res.text
    db = new_session()
    try:
        log = db.query(AuditLog).filter(AuditLog.action == "policy.versioned", AuditLog.target_id == created) \
            .order_by(AuditLog.created_at.desc()).first()
        assert "require_ai_detection" in log.details["weakened"]
    finally:
        db.close()


def test_dry_run_rejects_a_stored_invalid_policy(client, admin):
    headers, _ = admin
    name = f"legacy-dry-{uuid.uuid4().hex[:6]}"
    pid = create_policy(client, headers, "block_similarity: 0.9\n", name, region="us").json()["data"]["id"]
    db = new_session()
    try:
        db.execute(update(PolicyVersion).where(PolicyVersion.policy_id == uuid.UUID(pid))
                   .values(config={"mandatory_capabilities": {"metadata_forensics": ["made_up"]}}))
        db.commit()
    finally:
        db.close()
    res = client.post(f"{API}/policies/{pid}/evaluate", headers=headers, json={"facts": {}})
    assert res.status_code == 422 and res.json()["error"]["code"] == "invalid_policy"


@requires_opa
def test_legacy_invalid_policy_never_produces_go(client, admin):
    """A policy saved before validation existed must not execute. The analysis is FLAG, not GO."""
    headers, _ = admin
    region = "eu"
    pid = create_policy(client, headers, "block_similarity: 0.9\n", f"legacy-{uuid.uuid4().hex[:6]}", region=region,
                        reason="baseline").json()["data"]["id"]
    db = new_session()
    try:
        db.execute(update(PolicyVersion).where(PolicyVersion.policy_id == uuid.UUID(pid))
                   .values(config={"mandatory_modules": ["rights_radar"], "mandatory_capabilities": {
                       "metadata_forensics": ["made_up_capability"]}}))
        db.execute(update(Policy).where(Policy.id == uuid.UUID(pid)).values(active=True))
        db.commit()
    finally:
        db.close()
    try:
        asset = upload(client, headers, image_bytes(21)).json()["data"]
        res = client.post(f"{API}/analysis", headers=headers, json={"asset_id": asset["id"], "region": region,
                                                                    "declared": {"creator": "x"}})
        job = res.json()["data"]["id"]
        from app.services.analysis_service import run_job
        run_job(uuid.UUID(job))
        out = results(client, headers, job)
        assert out["decision"]["verdict"] == "FLAG"
        assert out["modules"]["policy_compliance"]["status"] == "failed"
        assert out["modules"]["policy_compliance"]["scores"]["opa_executed"] is False
    finally:
        db = new_session()
        db.execute(update(Policy).where(Policy.id == uuid.UUID(pid)).values(active=False))
        db.commit()
        db.close()


# ---------- results contract ----------

@requires_opa
def test_results_expose_capabilities_coverage_verdict_and_publication_state(client, admin):
    headers, _ = admin
    job = analyse(client, headers, upload(client, headers, image_bytes(31)).json()["data"]["id"], creator="A")
    out = results(client, headers, job)
    gen = out["modules"]["generator_detection"]
    assert gen["status"] == "partial" and "image_ai_classifier" in gen["capabilities_unavailable"]
    assert gen["coverage"] is not None and gen["coverage"] < 1
    decision = out["decision"]
    assert decision["verdict"] == "FLAG"
    assert decision["automated_verdict"] == "FLAG"
    assert decision["review_status"] == "none"
    assert decision["publication_authorized"] is False
    assert "generator_detection" in decision["capability_gaps"]


@requires_opa
def test_signed_evidence_contains_both_policy_checksums(client, admin):
    headers, _ = admin
    job = analyse(client, headers, upload(client, headers, image_bytes(32)).json()["data"]["id"])
    bundle = client.get(f"{API}/evidence/{job}", headers=headers).json()["data"]["bundle"]
    integrity = bundle["policy_integrity"]
    assert len(integrity["policy_config_checksum"]) == 64
    assert len(integrity["rego_bundle_checksum"]) == 64
    assert integrity["opa_executed"] is True and integrity["integrity_complete"] is True


# ---------- publication gate, reviews and roles ----------

def flagged_asset(client, headers, seed):
    asset = upload(client, headers, image_bytes(seed)).json()["data"]
    return analyse(client, headers, asset["id"], creator="Studio")


def review(client, headers, job, outcome):
    return client.post(f"{API}/reviews", headers=headers,
                       json={"analysis_id": job, "outcome": outcome, "comments": f"reviewer says {outcome}"})


def test_flag_is_not_publishable_until_a_reviewer_approves(client, admin):
    headers, org = admin
    job = flagged_asset(client, headers, 41)
    asset_id = results(client, headers, job)  # noqa: F841 (ensures the job completed)
    asset = client.get(f"{API}/analysis/{job}", headers=headers).json()["data"]["asset_id"]
    assert client.post(f"{API}/provenance/{asset}/publish", headers=headers).status_code == 409
    assert review(client, headers, job, "approve").status_code == 201
    out = results(client, headers, job)
    assert out["decision"]["verdict"] == "FLAG"              # automated verdict is never rewritten
    assert out["decision"]["automated_verdict"] == "FLAG"
    assert out["decision"]["review_status"] == "approved"
    assert out["decision"]["publication_authorized"] is True
    assert client.post(f"{API}/provenance/{asset}/publish", headers=headers).status_code == 200


def test_latest_rejection_closes_the_gate_even_after_an_approval(client, admin):
    headers, _ = admin
    job = flagged_asset(client, headers, 42)
    assert review(client, headers, job, "approve").status_code == 201
    assert review(client, headers, job, "reject").status_code == 201
    out = results(client, headers, job)
    assert out["decision"]["review_status"] == "rejected" and out["decision"]["publication_authorized"] is False


def test_block_is_never_publishable_even_with_an_approval(client, admin):
    headers, _ = admin
    data = image_bytes(43)
    client.post(f"{API}/rights", headers=headers, data={"title": "Protected", "owner": "Owner"},
                files={"file": ("ref.png", data, "image/png")})
    asset = upload(client, headers, data).json()["data"]
    job = analyse(client, headers, asset["id"])
    assert results(client, headers, job)["decision"]["verdict"] == "BLOCK"
    review(client, headers, job, "approve")
    res = client.post(f"{API}/provenance/{asset['id']}/publish", headers=headers)
    assert res.status_code == 409 and res.json()["error"]["details"]["reason"] == "BLOCK is never publishable"


def test_reviewer_from_another_organisation_cannot_review_or_see_the_analysis(client, admin):
    headers, _ = admin
    job = flagged_asset(client, headers, 44)
    other_headers, _ = make_user(None, "reviewer")
    assert review(client, other_headers, job, "approve").status_code == 409
    assert client.get(f"{API}/analysis/{job}/results", headers=other_headers).status_code == 404


def test_analyst_and_reviewer_cannot_publish(client, admin):
    headers, org = admin
    job = flagged_asset(client, headers, 45)
    asset = client.get(f"{API}/analysis/{job}", headers=headers).json()["data"]["asset_id"]
    review(client, headers, job, "approve")
    analyst, _ = make_user(org, "analyst")
    reviewer, _ = make_user(org, "reviewer")
    assert client.post(f"{API}/provenance/{asset}/publish", headers=analyst).status_code == 403
    assert client.post(f"{API}/provenance/{asset}/publish", headers=reviewer).status_code == 403


def test_publisher_publishes_only_after_authorisation(client, admin):
    headers, org = admin
    job = flagged_asset(client, headers, 46)
    asset = client.get(f"{API}/analysis/{job}", headers=headers).json()["data"]["asset_id"]
    publisher, _ = make_user(org, "publisher")
    assert client.post(f"{API}/provenance/{asset}/publish", headers=publisher).status_code == 409
    review(client, headers, job, "approve")
    assert client.post(f"{API}/provenance/{asset}/publish", headers=publisher).status_code == 200


def test_cross_organisation_asset_and_evidence_are_hidden(client, admin):
    headers, _ = admin
    job = flagged_asset(client, headers, 47)
    other_headers, _ = make_user(None, "administrator")
    assert client.get(f"{API}/evidence/{job}", headers=other_headers).status_code == 404
    assert client.get(f"{API}/analysis/{job}/results", headers=other_headers).status_code == 404
