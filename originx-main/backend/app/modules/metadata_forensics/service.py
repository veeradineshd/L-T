"""Module 2. Rule-based consistency checks between metadata claims and content."""
from datetime import datetime, timedelta
import numpy as np
from app.modules.base import Finding, ModuleInput, ModuleOutput

NAME = "metadata_forensics"
EDITORS = ("photoshop", "gimp", "lightroom", "snapseed", "premiere", "audacity", "canva", "after effects")


def parse(value):
    for fmt, size in (("%Y:%m:%d %H:%M:%S", 19), ("D:%Y%m%d%H%M%S", 16)):
        try:
            return datetime.strptime(str(value)[:size], fmt)
        except ValueError:
            pass
    return None


def prnu_correlation(gray: np.ndarray, reference: np.ndarray) -> float:
    """Interface only: needs a same-size reference fingerprint built by a validated method."""
    import cv2
    residual = gray.astype(float) - cv2.GaussianBlur(gray.astype(float), (5, 5), 0)
    return float(np.corrcoef(residual.ravel(), reference.ravel())[0, 1])


def analyse(inp: ModuleInput) -> ModuleOutput:
    out = ModuleOutput(module=NAME, model_name="rule-based metadata checks", limitations=[
        "Metadata can be removed or forged. Metadata checks alone do not prove manipulation."])
    exif, info = inp.meta.get("exif", {}), inp.meta.get("info", {})

    def add(code, message, severity="review", **data):
        out.findings.append(Finding(code=code, message=message, severity=severity, data=data))

    # 1. EXIF and container tags: always attempted; unavailable only when extraction itself failed.
    readable = not inp.meta.get("extraction_error")
    out.record("exif_checks", readable, None if readable else "Metadata could not be parsed; EXIF checks did not run.")
    if not readable:
        add("METADATA_UNREADABLE", "Media could not be fully parsed")
    software = str(exif.get("Software") or info.get("Software") or info.get("Producer") or "")
    if any(e in software.lower() for e in EDITORS):
        add("EDITING_SOFTWARE", "Editing software recorded in metadata", "info", software=software)
    if inp.kind == "image" and not exif:
        add("NO_EXIF", "No EXIF present. This is common and is not evidence of manipulation", "info")

    # 2. Timestamp consistency: rule-based and always runnable; a missing timestamp is a fact, not a failure.
    taken = parse(exif.get("DateTimeOriginal") or info.get("CreationDate"))
    changed = parse(exif.get("DateTime") or info.get("ModDate"))
    out.record("timestamp_checks", True,
               None if taken or changed else "No parseable capture or modification timestamps were present.")
    if taken and changed and changed < taken:
        add("TIMESTAMP_ORDER", "Modification time precedes capture or creation time", contradiction=True)
    if taken and taken > datetime.now() + timedelta(days=1):
        add("FUTURE_TIMESTAMP", "Capture time is in the future", contradiction=True)

    # 3. Content consistency: needs decoded pixel dimensions, so image and video only.
    if inp.kind in ("image", "video"):
        claimed = (exif.get("ExifImageWidth"), exif.get("ExifImageHeight"))
        actual = (inp.meta.get("width"), inp.meta.get("height"))
        have_dims = all(actual)
        out.record("content_consistency_checks", have_dims,
                   None if have_dims else "Decoded dimensions unavailable; content consistency was not checked.")
        if all(claimed) and all(actual) and sorted(map(int, claimed)) != sorted(actual):
            add("DIMENSION_MISMATCH", "EXIF dimensions differ from decoded pixels", contradiction=True,
                claimed=claimed, actual=actual)

        # 4. PRNU camera attribution: needs a same-size reference fingerprint and a validated method. None is
        # bundled, so attribution is always recorded as unavailable rather than skipped silently.
        out.record("prnu_camera_attribution", False,
                   "PRNU camera attribution not performed: no reference fingerprint or validated method is installed.")

    out.scores = {"contradictions": sum(bool(f.data.get("contradiction")) for f in out.findings),
                  "camera": {k: exif[k] for k in ("Make", "Model") if k in exif}}
    return out.settle()
