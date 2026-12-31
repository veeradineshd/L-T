from __future__ import annotations

import mimetypes
import re
from pathlib import Path
from typing import Tuple

from app.core.exceptions import OriginXError

ALLOWED_EXTENSIONS = {
    # Images
    ".jpg": "image",
    ".jpeg": "image",
    ".png": "image",
    ".webp": "image",
    ".bmp": "image",
    ".tiff": "image",
    # Video
    ".mp4": "video",
    ".mov": "video",
    ".avi": "video",
    ".mkv": "video",
    ".webm": "video",
    # Audio
    ".wav": "audio",
    ".mp3": "audio",
    ".flac": "audio",
    ".ogg": "audio",
    ".m4a": "audio",
    # Documents
    ".pdf": "document",
    ".txt": "document",
    ".md": "document",
    ".csv": "document",
    ".json": "document",
}

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]")


def sanitize_filename(filename: str) -> str:
    base = Path(filename or "upload.bin").name
    cleaned = _SAFE_NAME_RE.sub("_", base).strip("._")
    return cleaned[:180] or "upload.bin"


def validate_upload(filename: str, content_type: str | None, size_bytes: int, max_bytes: int) -> Tuple[str, str, str]:
    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise OriginXError(
            400,
            "unsupported_file_type",
            f"File extension '{ext or '(none)'}' is not allowed. Supported: {sorted(ALLOWED_EXTENSIONS.keys())}",
        )
    if size_bytes <= 0:
        raise OriginXError(400, "empty_file", "Uploaded file is empty.")
    if size_bytes > max_bytes:
        raise OriginXError(
            413,
            "file_too_large",
            f"File size ({size_bytes} bytes) exceeds maximum allowed ({max_bytes} bytes).",
        )

    media_type = ALLOWED_EXTENSIONS[ext]
    resolved_ct = content_type or mimetypes.guess_type(safe_name)[0] or "application/octet-stream"
    return safe_name, media_type, resolved_ct


def safe_resolve_storage_path(storage_root: Path, storage_key: str) -> Path:
    root = storage_root.resolve()
    target = (root / storage_key).resolve()
    if not str(target).startswith(str(root)):
        raise OriginXError(400, "invalid_storage_path", "Path traversal attempt detected.")
    return target
