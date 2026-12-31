import io
import uuid
import zipfile
from app.services.analysis_service import run_job
from tests.conftest import image_bytes, make_user

API = "/api/v1"


def upload(client, headers, data, name="a.png", mime="image/png"):
    return client.post(f"{API}/assets/upload", headers=headers, files={"file": (name, data, mime)})


def analyse(client, headers, asset_id, **declared):
    res = client.post(f"{API}/analysis", headers=headers, json={"asset_id": asset_id, "declared": declared})
    assert res.status_code == 202, res.text
    job_id = res.json()["data"]["id"]
    run_job(uuid.UUID(job_id))
    return job_id


def results(client, headers, job_id):
    return client.get(f"{API}/analysis/{job_id}/results", headers=headers).json()["data"]


def test_health_and_auth(client):
    assert client.get(f"{API}/health").json()["data"]["status"] == "ok"
    assert client.get(f"{API}/health/ready").json()["data"]["database"]
    assert client.get(f"{API}/assets").status_code == 401
    bad = client.get(f"{API}/assets", headers={"Authorization": "Bearer nope"})
    assert bad.status_code == 401 and bad.json()["error"]["code"] == "unauthorized"


def test_upload_validation(client, admin):
    headers, _ = admin
    assert upload(client, headers, b"not an image").status_code == 415
    assert upload(client, headers, image_bytes(), "a.exe").status_code == 415
    ok = upload(client, headers, image_bytes(), "../../evil name.png")
    assert ok.status_code == 201 and "/" not in ok.json()["data"]["filename"]


def test_go_flow_evidence_graph_publish(client, admin):
    headers, _ = admin
    asset = upload(client, headers, image_bytes(2)).json()["data"]
    job = analyse(client, headers, asset["id"], creator="Studio A")
    out = results(client, headers, job)
    assert out["status"] == "completed", out
    assert len(out["modules"]) == 8
    # AI-generation detection is mandatory by default and no detector weights are configured, so the
    # module is partial (spectral observations ran, the classifier did not) and the verdict is FLAG.
    assert out["decision"]["verdict"] == "FLAG", out["decision"]
    assert out["modules"]["generator_detection"]["status"] == "partial"
    assert out["modules"]["generator_detection"]["capabilities_unavailable"] == ["image_ai_classifier"]
    assert {"AI-001", "MODULE-001"} <= set(out["decision"]["policy_ids"])
    assert "generator_detection" in out["decision"]["not_assessed"]
    for path in ("status", ""):
        assert client.get(f"{API}/analysis/{job}/{path}".rstrip("/"), headers=headers).status_code == 200
    graph = client.get(f"{API}/provenance/{asset['id']}", headers=headers).json()["data"]
    assert {e["label"] for e in graph["edges"]} >= {"CREATED_BY", "VERIFIED_BY"}
    assert client.get(f"{API}/provenance/{asset['id']}/lineage", headers=headers).status_code == 200
    assert client.get(f"{API}/provenance/{asset['id']}/export", headers=headers).status_code == 200
    assert client.get(f"{API}/evidence/{job}", headers=headers).status_code == 200
    check = client.post(f"{API}/evidence/{job}/verify", headers=headers).json()["data"]
    assert check["digest_matches"] and check["signature_valid"] and check["asset_integrity"]
    bundle = client.get(f"{API}/evidence/{job}/download", headers=headers)
    assert zipfile.ZipFile(io.BytesIO(bundle.content)).namelist() == ["evidence.json", "report.pdf"]
    # The publication gate is closed for FLAG until a reviewer approves the analysis.
    assert client.post(f"{API}/provenance/{asset['id']}/publish", headers=headers).status_code == 409
    review = {"analysis_id": job, "outcome": "approve", "comments": "Checked manually; AI check not configured"}
    assert client.post(f"{API}/reviews", headers=headers, json=review).status_code == 201
    assert client.post(f"{API}/provenance/{asset['id']}/publish", headers=headers).status_code == 200


def test_rights_match_blocks_and_cannot_publish(client, admin):
    headers, _ = admin
    data = image_bytes(3)
    right = client.post(f"{API}/rights", headers=headers, data={"title": "Protected", "owner": "Owner"},
                        files={"file": ("ref.png", data, "image/png")})
    assert right.status_code == 201, right.text
    asset = upload(client, headers, data).json()["data"]
    out = results(client, headers, analyse(client, headers, asset["id"]))
    assert out["decision"]["verdict"] == "BLOCK", out["decision"]
    assert "RIGHTS-001" in out["decision"]["policy_ids"]
    assert client.post(f"{API}/provenance/{asset['id']}/publish", headers=headers).status_code == 409


def test_revoked_consent_blocks_then_review_is_recorded(client, admin):
    headers, _ = admin
    body = {"person_name": "A Person", "consent_type": "face", "scope": ["ads"],
            "valid_from": "2020-01-01T00:00:00Z", "valid_until": "2099-01-01T00:00:00Z"}
    consent = client.post(f"{API}/consent", headers=headers, json=body).json()["data"]
    assert client.post(f"{API}/consent/{consent['id']}/revoke", headers=headers).json()["data"]["status"] == "revoked"
    asset = upload(client, headers, image_bytes(4)).json()["data"]
    job = analyse(client, headers, asset["id"], consent_ids=[consent["id"]], usage="ads")
    assert results(client, headers, job)["decision"]["verdict"] == "BLOCK"
    review = client.post(f"{API}/reviews", headers=headers,
                         json={"analysis_id": job, "outcome": "reject", "comments": "Consent withdrawn"})
    assert review.status_code == 201
    assert results(client, headers, job)["decision"]["verdict"] == "BLOCK"


def test_tenant_isolation_and_roles(client, admin):
    headers, org = admin
    asset = upload(client, headers, image_bytes(5)).json()["data"]
    other, _ = make_user()
    assert client.get(f"{API}/assets/{asset['id']}", headers=other).status_code == 404
    assert client.get(f"{API}/assets", headers=other).json()["meta"]["total"] == 0
    reviewer, _ = make_user(org, "reviewer")
    assert client.get(f"{API}/assets/{asset['id']}", headers=reviewer).status_code == 200
    assert upload(client, reviewer, image_bytes()).status_code == 403


def test_idempotency_cancel_and_video_audio_pdf(client, admin, tmp_path):
    import cv2
    import numpy as np
    import soundfile as sf
    from reportlab.pdfgen.canvas import Canvas
    headers, _ = admin
    sf.write(tmp_path / "a.wav", np.sin(np.linspace(0, 3000, 48000)) * 0.4, 16000)
    writer = cv2.VideoWriter(str(tmp_path / "v.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), 10, (160, 120))
    for i in range(30):
        writer.write(np.full((120, 160, 3), i * 8, np.uint8))
    writer.release()
    pdf = Canvas(str(tmp_path / "d.pdf"))
    pdf.drawString(50, 700, "hello")
    pdf.save()
    for name, mime in (("a.wav", "audio/wav"), ("v.mp4", "video/mp4"), ("d.pdf", "application/pdf")):
        res = upload(client, headers, (tmp_path / name).read_bytes(), name, mime)
        assert res.status_code == 201, res.text
        out = results(client, headers, analyse(client, headers, res.json()["data"]["id"]))
        assert out["status"] == "completed"
        assert not [k for k, v in out["modules"].items() if v["status"] == "failed"], out["modules"]
    body = {"asset_id": res.json()["data"]["id"]}
    keyed = {**headers, "Idempotency-Key": "same-key"}
    first = client.post(f"{API}/analysis", headers=keyed, json=body).json()["data"]["id"]
    assert client.post(f"{API}/analysis", headers=keyed, json=body).json()["data"]["id"] == first
    assert client.post(f"{API}/analysis/{first}/cancel", headers=headers).json()["data"]["status"] == "cancelled"


def test_policies_members_integrations(client, admin):
    headers, org = admin
    created = client.post(f"{API}/policies", headers=headers,
                          json={"name": "Strict", "region": "eu", "config_yaml": "block_similarity: 0.8"})
    assert created.status_code == 201, created.text
    pid = created.json()["data"]["id"]
    assert client.get(f"{API}/policies", headers=headers).status_code == 200
    assert client.get(f"{API}/policies/{pid}", headers=headers).status_code == 200
    dry = client.post(f"{API}/policies/{pid}/evaluate", headers=headers, json={"facts": {"ai_tool_tag": True}})
    assert dry.json()["data"]["flags"][0]["policy_id"] == "EU-AI-LABEL", dry.text
    bad = client.post(f"{API}/policies", headers=headers,
                      json={"name": "x", "region": "eu", "config_yaml": "rego: hack"})
    # V6 contract: malformed policies are structured 422 errors that name the offending field (was 400 in V4).
    assert bad.status_code == 422, bad.text
    assert any(d.get("field") == "rego" for d in bad.json()["error"]["details"])
    assert client.get(f"{API}/users", headers=headers).status_code == 200
    hook = {"name": "h", "kind": "webhook", "config": {"token": "abc"}}
    assert client.post(f"{API}/integrations", headers=headers, json=hook).status_code == 422
