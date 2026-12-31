from tests.api.test_flow import API, analyse, upload
from tests.conftest import image_bytes, make_user


def test_remaining_routes(client, admin):
    headers, org = admin

    def ok(method, path, **kw):
        res = client.request(method, API + path, headers=headers, **kw)
        assert res.is_success, f"{method} {path}: {res.text}"
        return res

    body = {"person_name": "P", "consent_type": "voice", "valid_from": "2026-01-01T00:00:00Z",
            "valid_until": "2028-01-01T00:00:00Z"}
    cid = ok("POST", "/consent", json=body).json()["data"]["id"]
    ok("GET", "/consent")
    ok("GET", f"/consent/{cid}")
    ok("PUT", f"/consent/{cid}", json={**body, "person_name": "Q"})
    rid = ok("POST", "/rights", data={"title": "T", "owner": "O"}).json()["data"]["id"]
    ok("GET", "/rights")
    ok("GET", f"/rights/{rid}")
    ok("PUT", f"/rights/{rid}", json={"title": "T2", "owner": "O", "licence_status": "licensed"})
    ok("DELETE", f"/rights/{rid}")
    aid = upload(client, headers, image_bytes(11)).json()["data"]["id"]
    job = analyse(client, headers, aid)
    ok("GET", "/analysis")
    ok("GET", f"/analysis/{job}")
    ok("GET", f"/assets/{aid}")
    ok("GET", f"/assets/{aid}/download-url")
    assert ok("GET", f"/assets/{aid}/content").content == image_bytes(11)
    ok("GET", f"/provenance/{aid}/history")
    ok("GET", "/reviews")
    member_headers, _ = make_user()
    email = client.get(f"{API}/auth/me", headers=member_headers).json()["data"]["user_id"] + "@example.com"
    mid = ok("POST", "/users", json={"email": email, "role": "analyst"}).json()["data"]["id"]
    ok("PUT", f"/users/{mid}", json={"role": "reviewer"})
    ok("DELETE", f"/users/{mid}")
    iid = ok("POST", "/integrations", json={"name": "n", "kind": "cms", "config": {}}).json()["data"]["id"]
    ok("GET", "/integrations")
    ok("DELETE", f"/integrations/{iid}")
    ok("DELETE", f"/assets/{aid}")
