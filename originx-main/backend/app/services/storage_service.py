from functools import lru_cache
from pathlib import Path
from app.core.config import get_settings
from app.core.exceptions import NotFound


@lru_cache
def supabase_admin():
    from supabase import create_client
    s = get_settings()
    return create_client(s.supabase_url, s.supabase_service_role_key)


class LocalStorage:
    """Development and tests only. No public or signed URLs."""

    def __init__(self, root: str):
        self.root = Path(root).resolve()

    def _path(self, bucket: str, key: str) -> Path:
        p = (self.root / bucket / key).resolve()
        if not p.is_relative_to(self.root):
            raise NotFound("Invalid storage path")
        return p

    def put(self, bucket: str, key: str, data: bytes, mime: str) -> str:
        p = self._path(bucket, key)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "xb") as f:  # originals are never overwritten
            f.write(data)
        return key

    def get(self, bucket: str, key: str) -> bytes:
        try:
            return self._path(bucket, key).read_bytes()
        except FileNotFoundError as exc:
            raise NotFound("Stored file is missing") from exc

    def signed_url(self, bucket: str, key: str) -> str | None:
        return None


class SupabaseStorage:
    def put(self, bucket: str, key: str, data: bytes, mime: str) -> str:
        supabase_admin().storage.from_(bucket).upload(key, data, {"content-type": mime, "upsert": "false"})
        return key

    def get(self, bucket: str, key: str) -> bytes:
        return supabase_admin().storage.from_(bucket).download(key)

    def signed_url(self, bucket: str, key: str) -> str | None:
        res = supabase_admin().storage.from_(bucket).create_signed_url(key, get_settings().signed_url_seconds)
        return res.get("signedURL") or res.get("signedUrl")


def storage():
    s = get_settings()
    return SupabaseStorage() if s.storage_backend == "supabase" else LocalStorage(s.local_storage_dir)
