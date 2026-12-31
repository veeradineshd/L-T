import io
import json
import os
import tempfile
import time
import uuid

TMP = tempfile.mkdtemp()
PG = os.environ.get("TEST_DATABASE_URL")  # optional: a migrated Postgres database
os.environ.update(APP_ENV="test", DATABASE_URL=PG or f"sqlite:///{TMP}/test.db", SUPABASE_URL="",
                  SUPABASE_JWT_SECRET="test-secret-" * 4, STORAGE_BACKEND="local", LOCAL_STORAGE_DIR=f"{TMP}/objects",
                  JOB_MODE="worker", DEMO_MODE="false", RATE_LIMIT_PER_MINUTE="10000", POLICY_DIR="./policies",
                  OPA_URL="", GENERATOR_MODEL_PATH="")

import jwt
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from app.database.connection import get_engine, new_session
from app.database.models import Base, Member, Organisation, Profile
from app.main import app

EXAMPLES: dict = {}


class Recorder(TestClient):
    """Keeps one real request/response pair per route for the API documentation."""

    def request(self, method, url, *args, **kwargs):
        res = super().request(method, url, *args, **kwargs)
        route = res.request.url.path
        if res.is_success and "json" in res.headers.get("content-type", ""):
            import re
            key = f"{method.upper()} " + re.sub(r"[0-9a-f]{8}-[0-9a-f-]{27}", "{id}", route)
            EXAMPLES.setdefault(key, {"request": kwargs.get("json"), "response": res.json()})
        return res


def pytest_sessionfinish(session, exitstatus):
    if os.environ.get("RECORD_EXAMPLES"):
        with open(os.environ["RECORD_EXAMPLES"], "w") as f:
            json.dump(EXAMPLES, f, default=str)


@pytest.fixture(scope="session")
def client():
    if not PG:
        Base.metadata.create_all(get_engine())
    with Recorder(app) as c:
        yield c


def make_user(org_id=None, role="administrator"):
    db = new_session()
    user_id = uuid.uuid4()
    db.add(Profile(id=user_id, email=f"{user_id}@example.com"))
    if org_id is None:
        org = Organisation(name="Test org")
        db.add(org)
        db.flush()
        org_id = org.id
    db.flush()
    db.add(Member(organisation_id=org_id, user_id=user_id, role=role))
    db.commit()
    db.close()
    token = jwt.encode({"sub": str(user_id), "aud": "authenticated", "role": "authenticated",
                        "exp": int(time.time()) + 3600}, os.environ["SUPABASE_JWT_SECRET"], algorithm="HS256")
    return {"Authorization": f"Bearer {token}"}, org_id


@pytest.fixture
def admin(client):
    return make_user()


def image_bytes(seed=1, fmt="PNG") -> bytes:
    blocks = np.random.default_rng(seed).integers(0, 255, (12, 12, 3), np.uint8)
    buf = io.BytesIO()
    Image.fromarray(blocks).resize((384, 384), Image.NEAREST).save(buf, fmt)
    return buf.getvalue()
