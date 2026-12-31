"""Module 1. Forensic observations always; an AI likelihood only when a validated model actually executed.

Capabilities are media-specific and come from app/modules/capability_registry.py. A capability that did not
execute is never reported as a negative result.
"""
from pathlib import Path
import numpy as np
from app.core.config import get_settings
from app.modules.base import Finding, ModuleInput, ModuleOutput
from app.modules.generator_detection import document_adapter
from app.utils.media_processing import load_audio, load_rgb, video_frames

NAME = "generator_detection"
AI_TOOLS = ("stable diffusion", "midjourney", "dall-e", "dalle", "firefly", "comfyui", "elevenlabs",
            "trainedalgorithmicmedia", "negative prompt:")


def spectral_ratio(gray: np.ndarray) -> float:
    power = np.abs(np.fft.fftshift(np.fft.fft2(gray.astype(float) - gray.mean()))) ** 2
    h, w = gray.shape
    yy, xx = np.ogrid[:h, :w]
    high = np.hypot((yy - h / 2) / h, (xx - w / 2) / w) > 0.25
    return float(power[high].sum() / (power.sum() + 1e-9))


class TorchAdapter:
    """TorchScript file: input 1x3x224x224 float in [0,1], output one logit per entry of CLASSES.
    You must train or license, and validate, these weights."""
    CLASSES = ["not_generated", "diffusion", "gan", "other_generator"]

    def __init__(self, path: str):
        import torch
        self.torch, self.model = torch, torch.jit.load(path, map_location="cpu").eval()
        self.version = Path(path).name

    def predict(self, rgb: np.ndarray) -> dict:
        import cv2
        x = self.torch.from_numpy(cv2.resize(rgb, (224, 224)).copy()).permute(2, 0, 1).float()[None] / 255
        with self.torch.no_grad():
            probs = self.torch.softmax(self.model(x), 1)[0].tolist()
        return dict(zip(self.CLASSES, probs))


def analyse(inp: ModuleInput) -> ModuleOutput:
    out = ModuleOutput(module=NAME, limitations=["Forensic observations are indicators, not proof of origin."])
    text = str({k: inp.meta.get(k) for k in ("info", "exif", "exiftool")}).lower()
    hits = [t for t in AI_TOOLS if t in text]
    out.record("metadata_tags", True)
    if hits:
        out.findings.append(Finding(code="AI_TOOL_TAG", severity="review", data={"tags": hits},
                                    message="Metadata names a generative tool. Metadata can be edited."))
    settings = get_settings()

    if inp.kind == "document":
        out.limitations.append("Document AI-content analysis needs a validated, registered model; none is installed.")
        adapter, reason = document_adapter.resolve_document_adapter(settings.document_adapter,
                                                                    settings.document_model_path)
        if adapter is None:
            out.record("document_ai_content_analysis", False,
                       f"{reason}. AI-written text was not assessed. Absence of a detector is not evidence of "
                       "human authorship.")
            out.scores["ai_likelihood"] = None
            return out.settle()
        text = document_adapter.extract_text(inp.path)
        if text is None:
            out.record("document_ai_content_analysis", False,
                       "Text could not be extracted from this document type; AI-written text was not assessed.")
            out.scores["ai_likelihood"] = None
            return out.settle()
        out.model_name, out.model_version = adapter.name, adapter.version
        try:
            result = adapter.predict(text)
        except Exception as exc:  # an adapter error is a failed check, never a completed one
            out.record("document_ai_content_analysis", False,
                       f"The document adapter raised an error ({type(exc).__name__}); the check failed.")
            out.scores["ai_likelihood"] = None
            out.scores["document_ai_outcome"] = "failed"
            return out.settle()
        problems = document_adapter.validate_output(result, adapter)
        if problems:
            out.record("document_ai_content_analysis", False,
                       "The document adapter output was rejected: " + "; ".join(problems) + ".")
            out.scores.update(ai_likelihood=None, document_ai_outcome="failed")
            return out.settle()
        if result["calibrated"] is not True:
            out.record("document_ai_content_analysis", False,
                       "The document adapter output is not calibrated, so it is not accepted as a completed check.")
            out.scores.update(ai_likelihood=None, document_ai_outcome="rejected_uncalibrated")
            return out.settle()
        out.scores.update(ai_likelihood=round(float(result["ai_probability"]), 4),
                          uncertainty=result.get("uncertainty"), calibrated=True, document_ai_outcome="completed")
        out.record("document_ai_content_analysis", True)
        return out.settle()

    frames = []
    if inp.kind == "image":
        frames = [np.array(load_rgb(inp.path))]
    elif inp.kind == "video":
        frames = [f[:, :, ::-1] for _, f in video_frames(inp.path, 8)]
    if inp.kind in ("image", "video") and not frames:
        # Applicable capabilities must always be recorded, so a decoding failure is visible, not silently absent.
        out.record("spectral_analysis", False, "No frames could be decoded; spectral analysis did not run.")
        out.record("video_frame_ai_classifier" if inp.kind == "video" else "image_ai_classifier", False,
                   "No frames could be decoded; AI generation was not assessed.")
        out.scores["ai_likelihood"] = None
        return out.settle()
    if frames:
        out.record("spectral_analysis", True)
        out.scores["high_frequency_energy_ratio"] = round(float(np.mean(
            [spectral_ratio(f.mean(axis=2)) for f in frames])), 4)
    elif inp.kind == "audio":
        import librosa
        y, _ = load_audio(inp.path, 60)
        out.record("spectral_analysis", True)
        out.scores["mean_spectral_flatness"] = round(float(librosa.feature.spectral_flatness(y=y).mean()), 5)

    classifier = {"image": "image_ai_classifier", "video": "video_frame_ai_classifier",
                  "audio": "audio_ai_classifier"}[inp.kind]
    if inp.kind == "audio":
        out.record(classifier, False, "No validated audio-generation detector is installed; audio AI generation was not assessed.")
        out.scores["ai_likelihood"] = None
    elif settings.generator_model_path and frames:
        model = TorchAdapter(settings.generator_model_path)
        preds = [model.predict(f) for f in frames]
        probs = {k: float(np.mean([p[k] for p in preds])) for k in model.CLASSES}
        likelihood = 1 - probs["not_generated"]
        family = max((k for k in probs if k != "not_generated"), key=probs.get)
        out.scores.update(ai_likelihood=round(likelihood, 4), uncertainty=round(1 - max(probs.values()), 4),
                          family_probabilities=probs, possible_family=family if likelihood >= 0.5 else None)
        out.model_version, out.model_name = model.version, "torchscript-generator"
        out.record(classifier, True)
    elif settings.demo_mode:
        out.status, out.model_version = "demo", "demo-mock"
        out.scores.update(ai_likelihood=round(int(inp.sha256[:2], 16) / 255, 4), possible_family=None)
        out.limitations.append("DEMO MODE: the likelihood is derived from the file hash. It is NOT a finding.")
        return out
    else:
        out.record(classifier, False,
                   "No validated detector weights are configured; AI generation was not assessed for this media type.")
        out.scores["ai_likelihood"] = None
    return out.settle()
