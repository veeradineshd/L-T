from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any, Tuple

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey


def canonical_json_bytes(payload: Any) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")


def load_or_create_signing_key(key_path: Path) -> Ed25519PrivateKey:
    if key_path.exists():
        data = key_path.read_bytes()
        key = serialization.load_pem_private_key(data, password=None)
        if isinstance(key, Ed25519PrivateKey):
            return key

    key_path.parent.mkdir(parents=True, exist_ok=True)
    key = Ed25519PrivateKey.generate()
    pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    key_path.write_bytes(pem)
    return key


def sign_payload(key: Ed25519PrivateKey, payload: Any) -> Tuple[str, str]:
    raw = canonical_json_bytes(payload)
    sig = key.sign(raw)
    pub_pem = key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("utf-8")
    return base64.b64encode(sig).decode("ascii"), pub_pem


def verify_signature(public_key_pem: str, payload: Any, signature_b64: str) -> bool:
    try:
        pub = serialization.load_pem_public_key(public_key_pem.encode("utf-8"))
        if not isinstance(pub, Ed25519PublicKey):
            return False
        sig = base64.b64decode(signature_b64)
        pub.verify(sig, canonical_json_bytes(payload))
        return True
    except Exception:
        return False
