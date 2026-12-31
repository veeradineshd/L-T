from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

from PIL import ExifTags, Image

from app.modules.base import ModuleResult
from app.utils.hashing import compute_phash, sha256_file


def run_metadata_forensics(file_path: Path, media_type: str, content_type: str) -> ModuleResult:
    """Module 2: Metadata and Content Contradiction Forensics.

    Extracts real cryptographic hashes, perceptual fingerprint, file size, format,
    and EXIF tags (for images). Missing metadata is explicitly reported as neutral
    and NOT treated as proof of manipulation.
    """
    sha256 = sha256_file(file_path)
    size_bytes = file_path.stat().st_size
    phash = compute_phash(file_path) if media_type == "image" else None

    exif_data: Dict[str, Any] = {}
    suspicious_flags: List[str] = []
    width = None
    height = None
    image_format = None

    if media_type == "image":
        try:
            with Image.open(file_path) as img:
                width, height = img.size
                image_format = img.format
                raw_exif = img.getexif()
                if raw_exif:
                    for tag_id, value in raw_exif.items():
                        tag_name = ExifTags.TAGS.get(tag_id, str(tag_id))
                        if isinstance(value, bytes):
                            exif_data[tag_name] = f"<bytes:{len(value)}>"
                        else:
                            exif_data[tag_name] = str(value)[:256]
        except Exception as exc:
            suspicious_flags.append(f"Image metadata parse error: {exc}")

        software = str(exif_data.get("Software", "")).lower()
        for tool in ("photoshop", "gimp", "midjourney", "stable diffusion", "dall-e", "firefly", "comfyui"):
            if tool in software:
                suspicious_flags.append(f"Software tag mentions '{tool}'.")

    has_exif = len(exif_data) > 0
    severity = "medium" if suspicious_flags else "info"
    summary = (
        f"Metadata extracted ({len(exif_data)} EXIF tags). "
        + (f"{len(suspicious_flags)} notable indicator(s) found." if suspicious_flags else "No metadata contradictions detected.")
    )
    if media_type == "image" and not has_exif:
        summary += " Note: missing EXIF metadata is NOT treated as proof of manipulation."

    return ModuleResult(
        module_name="metadata_forensics",
        status="completed",
        severity=severity,
        confidence=None,
        model_id="originx-metadata-forensics",
        model_version="1.0.0",
        method="cryptographic",
        summary=summary,
        details={
            "sha256": sha256,
            "phash": phash,
            "size_bytes": size_bytes,
            "content_type": content_type,
            "media_type": media_type,
            "image_format": image_format,
            "dimensions": {"width": width, "height": height} if width and height else None,
            "exif_tag_count": len(exif_data),
            "exif": exif_data,
            "missing_metadata_is_proof": False,
            "suspicious_indicators": suspicious_flags,
        },
    )
