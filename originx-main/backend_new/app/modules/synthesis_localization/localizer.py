from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

import numpy as np
from PIL import Image

from app.modules.base import ModuleResult


def run_synthesis_localization(file_path: Path, media_type: str) -> ModuleResult:
    """Module 3: Partial Synthesis Localization.

    For images, computes a real block-wise high-frequency variance statistic
    (explicitly labelled as `heuristic`, NOT a validated deepfake localization model).
    Does NOT generate fake manipulation heatmaps.
    """
    if media_type != "image":
        return ModuleResult(
            module_name="synthesis_localization",
            status="unavailable",
            severity="info",
            confidence=None,
            model_id="localization-heuristic",
            model_version="1.0.0",
            method="unavailable",
            summary=f"Localization for media_type='{media_type}' requires a validated frame/segment model (not installed).",
            details={"media_type": media_type, "regions": []},
        )

    try:
        with Image.open(file_path) as img:
            gray = img.convert("L")
            w, h = gray.size
            arr = np.asarray(gray, dtype=np.float32)
    except Exception as exc:
        return ModuleResult(
            module_name="synthesis_localization",
            status="error",
            severity="medium",
            method="heuristic",
            summary=f"Failed to decode image for localization: {exc}",
        )

    # Compute 4x4 grid local variance heuristic (transparent statistical measure)
    grid = 4
    bh = max(1, h // grid)
    bw = max(1, w // grid)
    block_stats: List[Dict[str, Any]] = []
    variances: List[float] = []
    for r in range(grid):
        for c in range(grid):
            patch = arr[r * bh : (r + 1) * bh, c * bw : (c + 1) * bw]
            if patch.size == 0:
                continue
            v = float(np.var(patch))
            variances.append(v)
            block_stats.append(
                {
                    "row": r,
                    "col": c,
                    "x": c * bw,
                    "y": r * bh,
                    "width": bw,
                    "height": bh,
                    "variance": round(v, 2),
                }
            )

    mean_var = float(np.mean(variances)) if variances else 0.0
    std_var = float(np.std(variances)) if variances else 0.0
    outlier_blocks = [
        b for b in block_stats if std_var > 0 and abs(b["variance"] - mean_var) > 2.0 * std_var
    ]

    return ModuleResult(
        module_name="synthesis_localization",
        status="completed",
        severity="low" if outlier_blocks else "info",
        confidence=None,
        model_id="block-variance-heuristic",
        model_version="1.0.0",
        method="heuristic",
        summary=(
            f"Heuristic 4x4 block variance scan completed: {len(outlier_blocks)} statistical outlier region(s). "
            "This is a heuristic signal, NOT a validated manipulation heatmap."
        ),
        details={
            "method_note": "Heuristic local variance only; no fake manipulation heatmap generated.",
            "image_dimensions": {"width": w, "height": h},
            "mean_block_variance": round(mean_var, 2),
            "std_block_variance": round(std_var, 2),
            "outlier_regions": outlier_blocks,
        },
    )
