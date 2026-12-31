from __future__ import annotations

import io
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
from PIL import Image, ImageEnhance

from app.modules.base import ModuleResult
from app.utils.hashing import compute_phash, hamming_distance_hex


def _dhash_from_image(img: Image.Image) -> str:
    gray = img.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    arr = np.asarray(gray, dtype=np.int16)
    diff = arr[:, 1:] > arr[:, :-1]
    val = 0
    for bit in diff.flatten():
        val = (val << 1) | int(bool(bit))
    return f"{val:016x}"


def run_adversarial_robustness(file_path: Path, media_type: str) -> ModuleResult:
    """Module 8: Adversarial Red-Team Robustness.

    Applies real deterministic image transformations (JPEG recompression, resize,
    brightness shift, center crop, metadata stripping) and measures actual
    perceptual-hash Hamming distances between original and transformed images.
    """
    if media_type != "image":
        return ModuleResult(
            module_name="adversarial_robustness",
            status="unavailable",
            severity="info",
            confidence=None,
            model_id="originx-robustness-suite",
            model_version="1.0.0",
            method="unavailable",
            summary=f"Adversarial transform testing for media_type='{media_type}' is not available in this build.",
            details={"media_type": media_type, "transforms": []},
        )

    try:
        orig_img = Image.open(file_path).convert("RGB")
    except Exception as exc:
        return ModuleResult(
            module_name="adversarial_robustness",
            status="error",
            severity="medium",
            method="heuristic",
            summary=f"Could not open image for robustness tests: {exc}",
        )

    orig_hash = _dhash_from_image(orig_img)
    w, h = orig_img.size
    results: List[Dict[str, Any]] = []

    transforms = [
        ("jpeg_q70", lambda im: _recompress_jpeg(im, 70)),
        ("jpeg_q40", lambda im: _recompress_jpeg(im, 40)),
        ("resize_50pct", lambda im: im.resize((max(16, w // 2), max(16, h // 2)), Image.Resampling.LANCZOS)),
        ("brightness_plus15pct", lambda im: ImageEnhance.Brightness(im).enhance(1.15)),
        ("center_crop_90pct", lambda im: _center_crop(im, 0.90)),
        ("metadata_strip", lambda im: Image.frombytes(im.mode, im.size, im.tobytes())),
    ]

    for name, fn in transforms:
        try:
            t_img = fn(orig_img)
            t_hash = _dhash_from_image(t_img)
            dist = hamming_distance_hex(orig_hash, t_hash)
            results.append(
                {
                    "transform": name,
                    "original_dhash": orig_hash,
                    "transformed_dhash": t_hash,
                    "hamming_distance": dist,
                    "fingerprint_stable": dist is not None and dist <= 8,
                }
            )
        except Exception as exc:
            results.append({"transform": name, "error": str(exc)})

    stable_count = sum(1 for r in results if r.get("fingerprint_stable"))
    return ModuleResult(
        module_name="adversarial_robustness",
        status="completed",
        severity="info",
        confidence=None,
        model_id="originx-robustness-suite",
        model_version="1.0.0",
        method="cryptographic",
        summary=(
            f"Ran {len(results)} deterministic transformation test(s); "
            f"{stable_count}/{len(results)} preserved perceptual fingerprint within Hamming distance <= 8."
        ),
        details={
            "original_dhash": orig_hash,
            "original_phash": compute_phash(file_path),
            "transforms": results,
            "note": "Measured fingerprint stability under transforms; does not claim benchmark accuracy.",
        },
    )


def _recompress_jpeg(img: Image.Image, quality: int) -> Image.Image:
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality)
    buf.seek(0)
    return Image.open(buf).convert("RGB")


def _center_crop(img: Image.Image, ratio: float) -> Image.Image:
    w, h = img.size
    nw, nh = max(16, int(w * ratio)), max(16, int(h * ratio))
    left = (w - nw) // 2
    top = (h - nh) // 2
    return img.crop((left, top, left + nw, top + nh))
