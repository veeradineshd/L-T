import base64
import io
import json
import zipfile
from functools import lru_cache
from xml.sax.saxutils import escape
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from app.core.config import get_settings
from app.utils.hashing import canonical, sha256_bytes

NOTICE = ("Signature verification shows this record has not changed since signing. It does not prove the "
          "findings are correct and does not guarantee legal admissibility.")


@lru_cache
def _ephemeral() -> Ed25519PrivateKey:
    return Ed25519PrivateKey.generate()


def signing_key() -> Ed25519PrivateKey:
    seed = get_settings().evidence_signing_key
    return Ed25519PrivateKey.from_private_bytes(base64.b64decode(seed)) if seed else _ephemeral()


def public_b64() -> str:
    raw = signing_key().public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.b64encode(raw).decode()


def sign(bundle: dict) -> tuple[str, str, str]:
    data = canonical(bundle)
    return sha256_bytes(data), base64.b64encode(signing_key().sign(data)).decode(), public_b64()


def verify(bundle: dict, digest: str, signature: str, public_key: str) -> dict:
    data = canonical(bundle)
    try:
        Ed25519PublicKey.from_public_bytes(base64.b64decode(public_key)).verify(base64.b64decode(signature), data)
        signature_ok = True
    except (InvalidSignature, ValueError):
        signature_ok = False
    return {"digest_matches": sha256_bytes(data) == digest, "signature_valid": signature_ok,
            "signed_by_current_server_key": public_key == public_b64(), "notice": NOTICE}


def pdf(evidence) -> bytes:
    b, style = evidence.bundle, getSampleStyleSheet()
    buf = io.BytesIO()
    story = []

    def add(value, kind="BodyText"):
        story.extend([Paragraph(escape(str(value)), style[kind]), Spacer(1, 4)])

    add("ORIGINX evidence report", "Title")
    add(f"Verdict: {b['decision']['verdict']} (risk {b['decision']['risk_level']})", "Heading2")
    add(f"Asset: {b['asset']['filename']} ({b['asset']['id']})")
    add(f"Asset SHA-256: {b['asset']['sha256']}")
    add(f"Analysis: {b['analysis_id']} at {b['created_at']}")
    for reason in b["decision"]["explanations"]:
        add(reason)
    for name, out in b["modules"].items():
        add(f"{name}: {out['status']} (model {out['model_version']})", "Heading3")
        for f in out["findings"]:
            add(f"[{f['severity']}] {f['message']}")
        for limit in out["limitations"]:
            add("Limitation: " + limit)
    add(f"Record digest: {evidence.digest}")
    add(f"Signature: {evidence.signature}")
    add(NOTICE)
    SimpleDocTemplate(buf).build(story)
    return buf.getvalue()


def export(evidence, fmt: str) -> tuple[bytes, str]:
    record = {"bundle": evidence.bundle, "digest": evidence.digest, "signature": evidence.signature,
              "public_key": evidence.public_key, "algorithm": "Ed25519", "notice": NOTICE}
    if fmt == "json":
        return json.dumps(record, indent=2).encode(), "application/json"
    if fmt == "pdf":
        return pdf(evidence), "application/pdf"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("evidence.json", json.dumps(record, indent=2))
        z.writestr("report.pdf", pdf(evidence))
    return buf.getvalue(), "application/zip"
