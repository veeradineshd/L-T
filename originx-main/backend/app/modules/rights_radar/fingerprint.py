"""Perceptual hashes and compact descriptors. These are not semantic embeddings."""
import base64
import cv2
import imagehash
import numpy as np
from PIL import Image
from app.utils.media_processing import load_audio, load_rgb, video_frames


def _unit(v: np.ndarray) -> list[float]:
    return (v / (np.linalg.norm(v) + 1e-9)).astype(float).round(6).tolist()


def image_print(im: Image.Image) -> dict:
    rgb = np.array(im.convert("RGB"))
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    colour = cv2.calcHist([hsv], [0, 1], None, [12, 4], [0, 180, 0, 256]).ravel()
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    layout = cv2.resize(cv2.Canny(gray, 80, 160), (16, 16), interpolation=cv2.INTER_AREA).ravel().astype(float)
    big = cv2.resize(gray, (512, max(int(512 * gray.shape[0] / gray.shape[1]), 32)))
    points, desc = cv2.ORB_create(250).detectAndCompute(big, None)
    orb = None if desc is None else {"points": [[round(k.pt[0], 1), round(k.pt[1], 1)] for k in points],
                                     "descriptors": base64.b64encode(desc.tobytes()).decode()}
    return {"phash": str(imagehash.phash(im)), "style": _unit(np.sqrt(colour)), "composition": _unit(layout), "orb": orb}


def fingerprint(path: str, kind: str) -> dict:
    if kind == "image":
        return {"kind": kind, "frames": [image_print(load_rgb(path))]}
    if kind == "video":
        return {"kind": kind, "frames": [image_print(Image.fromarray(f[:, :, ::-1].copy()))
                                         for _, f in video_frames(path, 8)]}
    if kind == "audio":
        import librosa
        y, sr = load_audio(path, 120)
        m = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=20)[1:]
        return {"kind": kind, "audio": _unit(np.concatenate([m.mean(axis=1), m.std(axis=1)]))}
    return {"kind": kind}


def logo_match(a: dict | None, b: dict | None) -> float:
    """Fraction of reference keypoints fitting one geometric transform (copied logo or cropped region)."""
    if not a or not b:
        return 0.0

    def load(o):
        return (np.array(o["points"], np.float32),
                np.frombuffer(base64.b64decode(o["descriptors"]), np.uint8).reshape(-1, 32))

    (p1, d1), (p2, d2) = load(a), load(b)
    matches = [m for m in cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True).match(d2, d1) if m.distance < 48]
    if len(matches) < 12:
        return 0.0
    _, mask = cv2.findHomography(np.array([p2[m.queryIdx] for m in matches]),
                                 np.array([p1[m.trainIdx] for m in matches]), cv2.RANSAC, 5.0)
    return 0.0 if mask is None else float(mask.sum()) / len(p2)
