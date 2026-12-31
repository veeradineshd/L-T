import io
import json
import shutil
import subprocess
import cv2
import numpy as np
from PIL import ExifTags, Image
from pypdf import PdfReader
from app.core.config import get_settings


def load_rgb(path: str) -> Image.Image:
    with Image.open(path) as im:
        return im.convert("RGB")


def video_frames(path: str, count: int = 12) -> list[tuple[float, np.ndarray]]:
    cap = cv2.VideoCapture(path)
    total, fps = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)), cap.get(cv2.CAP_PROP_FPS) or 25
    frames = []
    for idx in np.linspace(0, max(total - 1, 0), min(count, max(total, 1))).astype(int):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
        ok, frame = cap.read()
        if ok:
            frames.append((round(float(idx) / fps, 3), frame))
    cap.release()
    return frames


def load_audio(path: str, seconds: int = 600):
    import librosa
    return librosa.load(path, sr=16000, mono=True, duration=seconds)


def exiftool(path: str) -> dict | None:
    exe = shutil.which(get_settings().exiftool_path)
    if not exe:
        return None
    try:
        out = subprocess.run([exe, "-j", "-n", "--", path], capture_output=True, timeout=30, check=True).stdout
        data = json.loads(out)[0]
        return {k: v for k, v in data.items() if k not in ("SourceFile", "Directory", "FileName")}
    except (subprocess.SubprocessError, ValueError, IndexError):
        return None


def extract_metadata(path: str, kind: str) -> dict:
    meta: dict = {"exiftool_available": False, "exif": {}, "info": {}}
    tool = exiftool(path)
    if tool is not None:
        meta.update(exiftool_available=True, exiftool=json.loads(json.dumps(tool, default=str)))
    try:
        if kind == "image":
            with Image.open(path) as im:
                meta["width"], meta["height"] = im.size
                exif = im.getexif()
                tags = {**dict(exif), **dict(exif.get_ifd(0x8769))}
                meta["exif"] = {ExifTags.TAGS.get(k, str(k)): str(v)[:300] for k, v in tags.items() if k != 0x927C}
                meta["info"] = {str(k): str(v)[:1000] for k, v in im.info.items() if isinstance(v, str)}
        elif kind == "video":
            cap = cv2.VideoCapture(path)
            fps, n = cap.get(cv2.CAP_PROP_FPS), cap.get(cv2.CAP_PROP_FRAME_COUNT)
            meta.update(width=int(cap.get(3)), height=int(cap.get(4)), fps=fps,
                        duration=round(n / fps, 2) if fps else None)
            cap.release()
        elif kind == "audio":
            y, sr = load_audio(path)
            meta.update(duration=round(len(y) / sr, 2), analysis_sample_rate=sr)
        else:
            pdf = PdfReader(path)
            meta["pages"] = len(pdf.pages)
            meta["info"] = {str(k).lstrip("/"): str(v)[:300] for k, v in (pdf.metadata or {}).items()}
    except Exception as exc:  # malformed media must not crash ingestion
        meta["extraction_error"] = type(exc).__name__
    return meta


def png_bytes(array: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(array).save(buf, "PNG")
    return buf.getvalue()
