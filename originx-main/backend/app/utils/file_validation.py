"""Extension, declared MIME type and magic bytes must all agree."""
import io
import re
from PIL import Image
from app.core.exceptions import TooLarge, Unsupported

Image.MAX_IMAGE_PIXELS = 50_000_000
TYPES = {"jpg": ("image/jpeg", "image"), "jpeg": ("image/jpeg", "image"), "png": ("image/png", "image"),
         "webp": ("image/webp", "image"), "mp4": ("video/mp4", "video"), "mov": ("video/quicktime", "video"),
         "mp3": ("audio/mpeg", "audio"), "wav": ("audio/wav", "audio"), "pdf": ("application/pdf", "document")}
ALIASES = {"audio/mp3": "audio/mpeg", "audio/x-wav": "audio/wav", "audio/wave": "audio/wav",
           "image/jpg": "image/jpeg", "application/octet-stream": None}


def sniff(data: bytes) -> str | None:
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "audio/wav"
    if data[4:8] == b"ftyp":
        return "video/quicktime" if data[8:12] == b"qt  " else "video/mp4"
    if data[4:8] in (b"moov", b"mdat", b"wide"):
        return "video/quicktime"
    if data[:3] == b"ID3" or (len(data) > 1 and data[0] == 0xFF and data[1] & 0xE0 == 0xE0):
        return "audio/mpeg"
    if data[:5] == b"%PDF-":
        return "application/pdf"
    return None


def safe_name(name: str) -> str:
    base = re.split(r"[\\/]", name)[-1]
    return re.sub(r"[^A-Za-z0-9._ -]", "_", base).strip(" .")[-120:] or "file"


def validate(filename: str, declared: str | None, data: bytes, max_bytes: int) -> tuple[str, str, str]:
    """Return (safe filename, mime, kind)."""
    if not data:
        raise Unsupported("File is empty")
    if len(data) > max_bytes:
        raise TooLarge(f"File exceeds {max_bytes // 1_000_000} MB")
    name = safe_name(filename)
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in TYPES:
        raise Unsupported("Unsupported file extension")
    mime, kind = TYPES[ext]
    declared = ALIASES.get(declared, declared)
    if sniff(data) != mime or (declared and declared != mime):
        raise Unsupported("File content, extension and MIME type do not match")
    if kind == "image":
        try:
            with Image.open(io.BytesIO(data)) as im:
                im.verify()
        except Exception as exc:
            raise Unsupported("Image is corrupt or too large to decode") from exc
    return name, mime, kind
