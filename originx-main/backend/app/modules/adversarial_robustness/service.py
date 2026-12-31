"""Module 8. Measures how stable fingerprints (and a detector, if present) are under transformations."""
import io
import imagehash
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance
from app.core.config import get_settings
from app.modules.base import Finding, ModuleInput, ModuleOutput
from app.utils.media_processing import load_rgb

NAME = "adversarial_robustness"


def jpeg(im, quality):
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=quality)
    return Image.open(buf).convert("RGB")


def watermark(im):
    copy = im.copy()
    ImageDraw.Draw(copy).rectangle([im.width * 0.6, im.height * 0.85, im.width, im.height], fill=(255, 255, 255))
    return copy


def small(im, factor):
    return im.resize((max(int(im.width * factor), 8), max(int(im.height * factor), 8)))


TRANSFORMS = {
    "metadata_strip": lambda im: Image.fromarray(np.array(im)),
    "crop_10pct": lambda im: im.crop((im.width // 20, im.height // 20,
                                      im.width - im.width // 20, im.height - im.height // 20)),
    "jpeg_q40": lambda im: jpeg(im, 40),
    "resize_50pct": lambda im: small(im, 0.5),
    "screenshot_sim": lambda im: jpeg(ImageEnhance.Brightness(small(im, 0.8)).enhance(1.05), 85),
    "watermark_overlay": watermark,
}


def compute_rates(labels: list[bool], predictions: list[bool]) -> dict:
    """False positive/negative rates from labelled data only; None when a class is absent."""
    neg = [p for l, p in zip(labels, predictions) if not l]
    pos = [p for l, p in zip(labels, predictions) if l]
    return {"false_positive_rate": sum(neg) / len(neg) if neg else None,
            "false_negative_rate": sum(not p for p in pos) / len(pos) if pos else None, "samples": len(labels)}


def analyse(inp: ModuleInput) -> ModuleOutput:
    out = ModuleOutput(module=NAME, model_name="pHash fingerprint stability", model_version="robustness-1.0",
                       limitations=[
        "Measures stability on this one file. It is not an accuracy or robustness guarantee.",
        "False positive and negative rates need a labelled dataset and are not reported per upload."])
    if inp.kind != "image":
        out.status = "not_applicable"
        out.limitations.append("Robustness transforms are implemented for images only in this version.")
        return out
    im = load_rgb(inp.path)
    base = imagehash.phash(im)
    # Two different things are measured. Fingerprint stability (perceptual hash under transforms) always runs.
    # Detector output stability needs a loaded detector; without one it is reported unavailable, never inferred.
    # Neither is a robustness or accuracy claim.
    detector = None
    if get_settings().generator_model_path:
        from app.modules.generator_detection.service import TorchAdapter
        detector = TorchAdapter(get_settings().generator_model_path)
        original = 1 - detector.predict(np.array(im))["not_generated"]
        out.model_name, out.model_version = "torchscript-generator", detector.version
    out.record("fingerprint_stability", True)
    out.record("detector_output_stability", detector is not None,
               None if detector is not None else
               "Detector output stability not measured: no AI detector is loaded, so its predictions were not tested under transforms.")
    rows = []
    for name, transform in TRANSFORMS.items():
        changed = transform(im)
        row = {"transform": name, "fingerprint_consistency": round(1 - (imagehash.phash(changed) - base) / 64, 4)}
        if detector:
            score = 1 - detector.predict(np.array(changed))["not_generated"]
            row.update(detector_score=round(score, 4), detector_delta=round(score - original, 4))
        rows.append(row)
    weak = [r["transform"] for r in rows
            if r["fingerprint_consistency"] < 0.875 or abs(r.get("detector_delta", 0)) > 0.2]
    if weak:
        out.findings.append(Finding(code="ROBUSTNESS_WEAKNESS", severity="info", data={"transforms": weak},
                                    message="Fingerprint or detector output is unstable under some transformations"))
    out.scores = {"comparisons": rows, "false_positive_rate": None, "false_negative_rate": None,
                  # Kept for compatibility with v2 clients. It is fingerprint stability only, never detector robustness.
                  "robustness": round(float(np.mean([r["fingerprint_consistency"] for r in rows])), 4),
                  "fingerprint_robustness": round(float(np.mean([r["fingerprint_consistency"] for r in rows])), 4),
                  "detector_output_stability": None}
    if detector:
        out.scores["detector_output_stability"] = round(float(np.mean([1 - abs(r["detector_delta"]) for r in rows])), 4)
    return out.settle()
