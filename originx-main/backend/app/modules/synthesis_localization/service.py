"""Module 3. Signal-level inconsistency maps. They localise anomalies, not proven synthesis."""
import io
import cv2
import numpy as np
from PIL import Image, ImageChops
from app.modules.base import Finding, ModuleInput, ModuleOutput
from app.utils.media_processing import load_audio, load_rgb, png_bytes, video_frames

NAME = "synthesis_localization"


def ela(im: Image.Image) -> np.ndarray:
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=90)
    return np.array(ImageChops.difference(im, Image.open(buf))).max(axis=2).astype(float)


def outliers(values: np.ndarray, z: float = 6.0) -> np.ndarray:
    if not len(values):
        return np.array([], int)
    median = np.median(values)
    mad = np.median(np.abs(values - median))
    return np.where((values - median) / (1.4826 * mad + 1e-6) > z)[0] if mad > 0 else np.array([], int)


def analyse(inp: ModuleInput) -> ModuleOutput:
    out = ModuleOutput(module=NAME, model_name="ELA / frame-difference / spectral-flatness heuristics",
                       model_version="signal-1.0", limitations=[
        "Highlighted areas are statistical anomalies. Ordinary edits, text and compression also cause them.",
        "These signal methods do not establish synthesis or manipulation."])
    if inp.kind not in ("image", "video", "audio"):
        out.status = "not_applicable"
        return out
    # Trained segmentation is attempted for visual media. No adapter is implemented in this version, so it is
    # always reported unavailable, even when a path is configured. It is never reported as completed.
    if inp.kind in ("image", "video"):
        out.record("ml_segmentation", False,
                   "Trained segmentation (U-Net, DeepLabV3+, SegFormer) is not available: no validated model adapter is installed.")
    if inp.kind == "image":
        out.record("ela_signal_analysis", True)
        im = load_rgb(inp.path)
        im.thumbnail((1600, 1600))
        diff = ela(im)
        rows, cols = np.array_split(np.arange(diff.shape[0]), 8), np.array_split(np.arange(diff.shape[1]), 8)
        cells = np.array([diff[np.ix_(r, c)].mean() if len(r) and len(c) else 0 for r in rows for c in cols])
        regions = [{"x": int(i % 8) / 8, "y": int(i // 8) / 8, "width": 0.125, "height": 0.125,
                    "value": round(float(cells[i]), 2)} for i in outliers(cells)]
        if regions:
            out.findings.append(Finding(code="COMPRESSION_INCONSISTENCY", severity="review",
                                        message="Regions recompress differently from the rest",
                                        data={"regions": regions}))
        heat = cv2.applyColorMap((diff / max(diff.max(), 1) * 255).astype(np.uint8), cv2.COLORMAP_INFERNO)
        if inp.save_artifact:
            out.artifacts.append({"type": "ela_heatmap", "mime": "image/png",
                                  "path": inp.save_artifact("ela.png", png_bytes(heat[:, :, ::-1].copy()), "image/png")})
    elif inp.kind == "video":
        out.record("frame_discontinuity_analysis", True)
        frames = video_frames(inp.path, 60)
        diffs = np.array([np.abs(frames[i][1].astype(float) - frames[i - 1][1]).mean()
                          for i in range(1, len(frames))])
        marks = [{"timestamp": frames[i + 1][0], "value": round(float(diffs[i]), 2)} for i in outliers(diffs)]
        if marks:
            out.findings.append(Finding(code="FRAME_DISCONTINUITY", severity="review",
                                        message="Abrupt changes between sampled frames (may be scene cuts)",
                                        data={"frames": marks}))
        out.limitations.append("Sampled frames only; the video's audio track is not analysed.")
    elif inp.kind == "audio":
        import librosa
        out.record("audio_spectral_anomaly_analysis", True)
        y, sr = load_audio(inp.path)
        flat = librosa.feature.spectral_flatness(y=y, hop_length=512)[0]
        size = sr // 512
        seg = np.array([flat[i:i + size].mean() for i in range(0, len(flat), size)])
        marks = [{"start": int(i), "end": int(i) + 1} for i in outliers(seg)]
        if marks:
            out.findings.append(Finding(code="AUDIO_SPECTRAL_ANOMALY", severity="review",
                                        message="Segments differ spectrally from the rest",
                                        data={"segments": marks}))
    return out.settle()
