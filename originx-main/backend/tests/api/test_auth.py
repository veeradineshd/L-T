import uuid
from types import SimpleNamespace as NS
from app.api import auth


def fake(uid, fail=False):
    session = NS(access_token="a", refresh_token="r", expires_in=3600)

    def login(body):
        if fail:
            raise RuntimeError("bad credentials")
        return NS(session=session)

    return NS(auth=NS(sign_up=lambda body: NS(user=NS(id=uid, identities=[1]), session=session),
                      sign_in_with_password=login, reset_password_for_email=lambda *a: None))


def test_register_login_recover_me(client, admin, monkeypatch):
    monkeypatch.setattr(auth, "anon", lambda: fake(str(uuid.uuid4())))
    body = {"email": f"{uuid.uuid4().hex}@example.com", "password": "long-password", "organisation_name": "Org"}
    assert client.post("/api/v1/auth/register", json=body).status_code == 201
    login = {"email": body["email"], "password": body["password"]}
    assert client.post("/api/v1/auth/login", json=login).json()["data"]["access_token"] == "a"
    assert client.post("/api/v1/auth/recover", json={"email": body["email"]}).status_code == 200
    me = client.get("/api/v1/auth/me", headers=admin[0]).json()["data"]
    assert me["memberships"][0]["role"] == "administrator"
    monkeypatch.setattr(auth, "anon", lambda: fake("", fail=True))
    assert client.post("/api/v1/auth/login", json=login).status_code == 401
