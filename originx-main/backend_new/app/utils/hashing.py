from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Optional

import numpy as np
from PIL import Image


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def compute_phash(path: Path) -> Optional[str]:
    """Compute a 64-bit perceptual difference hash (dHash) using Pillow + NumPy.
    Uses imagehash if installed, otherwise falls back to deterministic dHash."""
    try:
        img = Image.open(path).convert("L")
    except Exception:
        return None

    try:
        import imagehash  # type: ignore

        return str(imagehash.phash(img))
    except ImportError:
        resized = img.resize((9, 8), Image.Resampling.LANCZOS)
        arr = np.asarray(resized, dtype=np.int16)
        diff = arr[:, 1:] > arr[:, :-1]
        bits = diff.flatten()
        val = 0
        for bit in bits:
            val = (val << 1) | int(bool(bit))
        return f"{val:016x}"


def hamming_distance_hex(h1: Optional[str], h2: Optional[str]) -> Optional[int]:
    if not h1 or not h2 or len(h1) != len(h2):
        return None
    try:
        xor = int(h1, 16) ^ int(h2, 16)
        return xor.bit_count()
    except ValueError:
        return None
