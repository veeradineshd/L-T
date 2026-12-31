from __future__ import annotations

from pathlib import Path
from typing import Optional

import numpy as np
from PIL import Image

from app.modules.base import ModuleResult


def run_generator_detection(
    file_path: Path,
    media_type: str,
    metadata: Optional[dict] = None,
) -> ModuleResult:
    """Module 1: Generator Family Identification.

    Checks for validated pretrained detectors (torch/transformers) when available.
    When no pretrained checkpoint is installed, returns an explicit `unavailable`
    model status with transparent signal-level observations (no fabricated scores).
    """
    if media_type == "image":
        try:
            with Image.open(file_path) as img:
                w, h = img.size
                mode = img.mode
                fmt = img.format
                arr = np.asarray(img.convert("L"), dtype=np.float32)
                mean_luma = float(np.mean(arr))
                std_luma = float(np.std(arr))
        except Exception as exc:
            return ModuleResult(
                module_name="generator_detection",
                status="error",
                severity="medium",
                method="unavailable",
                summary=f"Unable to decode image for generator analysis: {exc}",
            )

        # Check if torch + pretrained model is available
        try:
            import torch  # type: ignore  # noqa: F401
            has_torch = True
        except ImportError:
            has_torch = False

        return ModuleResult(
            module_name="generator_detection",
            status="unavailable",
            severity="info",
            confidence=None,
            model_id="pretrained-detector-not-installed",
            model_version="0.0.0",
            method="unavailable",
            summary=(
                "No validated pretrained generator-family detector checkpoint is installed in this environment. "
                "No synthetic probability score was fabricated; manual or model-backed review is recommended."
            ),
            details={
                "torch_installed": has_torch,
                "media_type": media_type,
                "image_dimensions": {"width": w, "height": h},
                "color_mode": mode,
                "format": fmt,
                "luminance_stats": {
                    "mean": round(mean_luma, 3),
                    "std": round(std_luma, 3),
                },
                "generator_family": None,
                "note": "Install validated pretrained weights to enable model-backed generator family classification.",
            },
        )

    return ModuleResult(
        module_name="generator_detection",
        status="unavailable",
        severity="info",
        confidence=None,
        model_id="pretrained-detector-not-installed",
        model_version="0.0.0",
        method="unavailable",
        summary=(
            f"Validated pretrained generator detector for media_type='{media_type}' is not installed. "
            "No confidence score was fabricated."
        ),
        details={"media_type": media_type, "generator_family": None},
    )
