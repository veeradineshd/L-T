from datetime import datetime, timezone
from app.database.models import Consent
from app.database.repositories import Repo
from app.modules.identity_consent.service import status_of


def as_dict(c: Consent) -> dict:
    return {"id": str(c.id), "person_name": c.person_name, "consent_type": c.consent_type, "scope": c.scope,
            "valid_from": c.valid_from, "valid_until": c.valid_until, "revoked_at": c.revoked_at}


def view(c: Consent) -> dict:
    status = status_of({**as_dict(c), "scope": []}, None, datetime.now(timezone.utc))
    return {**as_dict(c), "notes": c.notes, "status": status}


def all_dicts(repo: Repo) -> list[dict]:
    return [as_dict(c) for c in repo.all(Consent)]
