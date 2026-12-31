"""Seed sample rights and consent data for an existing organisation (development only).
Usage: python -m scripts.seed_dev <organisation-id>   (register a user first to get one)"""
import sys
import uuid
from datetime import datetime, timezone
from app.core.config import get_settings
from app.database.connection import new_session
from app.database.models import Consent, Organisation, RightsAsset
from app.database.repositories import Repo


def main() -> None:
    if get_settings().app_env == "production":
        raise SystemExit("Refusing to seed a production database")
    org_id = uuid.UUID(sys.argv[1])
    db = new_session()
    if not db.get(Organisation, org_id):
        raise SystemExit("Organisation not found")
    repo = Repo(db, org_id)
    repo.add(RightsAsset, title="SAMPLE: Monsoon Over Nilgiris", owner="Sample Studios")
    repo.add(Consent, person_name="SAMPLE: Test Person", consent_type="face", scope=["advertising"],
             valid_from=datetime(2026, 1, 1, tzinfo=timezone.utc), valid_until=datetime(2028, 1, 1, tzinfo=timezone.utc))
    db.commit()
    print("Seeded sample records")


if __name__ == "__main__":
    main()
