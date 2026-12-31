import os
import uuid
from app.core.config import get_settings
from app.database.models import RightsAsset
from app.modules.rights_radar.fingerprint import fingerprint
from app.services.asset_service import temp_file
from app.services.storage_service import storage
from app.utils.file_validation import validate
from app.utils.hashing import sha256_bytes


def create(ctx, title: str, owner: str, licence_status: str, upload: tuple | None) -> RightsAsset:
    values = dict(id=uuid.uuid4(), title=title, owner=owner, licence_status=licence_status)
    if upload:
        filename, mime, data = upload
        s = get_settings()
        name, mime, kind = validate(filename, mime, data, s.max_upload_mb * 1_000_000)
        path = temp_file(data, name)
        try:
            values.update(fingerprint=fingerprint(path, kind), sha256=sha256_bytes(data))
        finally:
            os.unlink(path)
        values["storage_path"] = storage().put(s.media_bucket, f"{ctx.org_id}/rights/{values['id']}/{name}", data, mime)
    return ctx.repo.add(RightsAsset, **values)
