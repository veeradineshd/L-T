import pytest
from sqlalchemy import text
from app.database.connection import new_session
from tests.conftest import PG, image_bytes, make_user

pytestmark = pytest.mark.skipif(not PG, reason="needs TEST_DATABASE_URL (migrated Postgres)")


def test_rls_hides_other_organisations_and_evidence_is_append_only(client):
    import jwt
    headers, _ = make_user()
    client.post("/api/v1/assets/upload", headers=headers, files={"file": ("a.png", image_bytes(9), "image/png")})
    other, _ = make_user()
    db = new_session()
    db.info["claims"] = jwt.decode(other["Authorization"][7:], options={"verify_signature": False})
    assert db.execute(text("select count(*) from assets")).scalar() == 0  # no WHERE clause: RLS alone
    db.close()
    service = new_session()
    with pytest.raises(Exception, match="append-only"):
        service.execute(text("delete from audit_logs"))
    service.close()
