"""Module 5. Detects faces/voice activity and checks consent for identities the uploader declares."""
from datetime import datetime, timezone
import cv2
import numpy as np
from app.modules.base import Finding, ModuleInput, ModuleOutput
from app.utils.media_processing import load_audio, load_rgb, video_frames

NAME = "identity_consent"


class IdentityMatcher:
    """Adapter slot for a lawful, validated face/voice matcher. None is bundled, so no identity is
    inferred. An implementation must return consent record ids only, never biometric templates."""
    available = False


def count_faces(rgb: np.ndarray) -> int:
    cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    return len(cascade.detectMultiScale(cv2.cvtColor(np.ascontiguousarray(rgb), cv2.COLOR_RGB2GRAY), 1.1, 6,
                                        minSize=(40, 40)))


def voice_seconds(y: np.ndarray, sr: int) -> float:
    """Energy-based activity detection; it cannot tell speech from other sound."""
    import librosa
    rms = librosa.feature.rms(y=y)[0]
    return round(float((rms > max(0.01, rms.max() * 0.1)).sum() * 512 / sr), 2)


def aware(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def status_of(record: dict, usage: str | None, at: datetime) -> str:
    if record.get("revoked_at"):
        return "revoked"
    if aware(record["valid_until"]) < at:
        return "expired"
    if aware(record["valid_from"]) > at:
        return "not_yet_valid"
    if record["scope"] and usage not in record["scope"]:
        return "out_of_scope"
    return "active"


def analyse(inp: ModuleInput) -> ModuleOutput:
    out = ModuleOutput(module=NAME, limitations=[
        "No biometric identity matching is performed; identities come from uploader declarations.",
        "Face detection misses profiles and small or covered faces."])
    if inp.kind not in ("image", "video", "audio"):
        out.status = "not_applicable"
        out.limitations.append("Face and voice identity checks do not apply to this media type.")
        return out
    faces, voice = 0, 0.0
    if inp.kind in ("image", "video"):
        out.record("face_detection", True, "Face detection is a Haar cascade: it misses profiles and small or covered faces.")
        if inp.kind == "image":
            faces = count_faces(np.array(load_rgb(inp.path)))
        else:
            faces = max((count_faces(f[:, :, ::-1]) for _, f in video_frames(inp.path, 8)), default=0)
            out.limitations.append("Voices in video audio tracks are not analysed.")
    if inp.kind == "audio":
        out.record("voice_activity_detection", True,
                   "Voice activity detection is energy-based: it cannot tell speech from other sound.")
        voice = voice_seconds(*load_audio(inp.path))
    out.record("consent_validation", True)
    records, results = {c["id"]: c for c in inp.consents}, []
    for cid in inp.declared.get("consent_ids", []):
        record = records.get(cid)
        state = status_of(record, inp.declared.get("usage"), datetime.now(timezone.utc)) if record else "missing"
        entry = {"consent_id": cid, "status": state}
        if record:
            entry.update(person=record["person_name"], type=record["consent_type"], scope=record["scope"],
                         valid_until=record["valid_until"].isoformat())
        results.append(entry)
        out.findings.append(Finding(code=f"CONSENT_{state.upper()}", data=entry,
                                    severity="info" if state == "active" else "high",
                                    message=f"Declared identity consent is {state}"))
    undeclared = max(faces - sum(r.get("type") == "face" for r in results), 0)
    if voice > 1 and not any(r.get("type") == "voice" for r in results):
        undeclared += 1
    if undeclared:
        out.findings.append(Finding(code="UNDECLARED_IDENTITY", severity="review", data={"count": undeclared},
                                    message="A face or possible voice has no declared consent record"))
    # Identity matching is needed only when identities are present or declared. When it is needed and no
    # validated matcher exists, the module must not claim complete coverage.
    if faces or voice > 1 or results:
        out.record("identity_matching", IdentityMatcher.available,
                   None if IdentityMatcher.available else
                   "Identity matching is not installed; declared identities were not verified against the media.")
    out.scores = {"faces_detected": faces, "voice_activity_seconds": voice, "consents": results,
                  "undeclared_identities": undeclared}
    return out.settle()
