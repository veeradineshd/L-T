import base64
import pytest
from app.core.exceptions import Unsupported
from app.modules.adversarial_robustness.service import compute_rates
from app.modules.base import ModuleInput
from app.modules.metadata_forensics.service import analyse as metadata
from app.modules.registry import PIPELINE
from app.services.analysis_service import decide
from app.services.evidence_service import sign, verify
from app.utils.file_validation import validate
from app.utils.hashing import sha256_bytes


def test_hash():
    assert sha256_bytes(b"abc").startswith("ba7816bf")


def test_mime_mismatch():
    with pytest.raises(Unsupported):
        validate("a.png", "image/png", b"\xff\xd8\xff" + b"0" * 20, 1000)


def test_eight_modules_have_interfaces():
    assert len(PIPELINE) == 8 and all(callable(run) for _, run in PIPELINE)


def test_timestamp_contradiction():
    meta = {"exif": {"DateTimeOriginal": "2024:05:02 10:00:00", "DateTime": "2023:01:01 10:00:00"}}
    out = metadata(ModuleInput("x", "image", "x", "0" * 64, meta=meta))
    assert out.scores["contradictions"] == 1


def test_rates_need_labels():
    assert compute_rates([True], [True])["false_positive_rate"] is None
    assert compute_rates([False, True], [True, True])["false_positive_rate"] == 1


def test_tampering_is_detected():
    digest, sig, key = sign({"a": 1})
    assert verify({"a": 1}, digest, sig, key)["signature_valid"]
    assert not verify({"a": 2}, digest, sig, key)["signature_valid"]
    assert len(base64.b64decode(sig)) == 64


def test_verdict_fails_closed():
    # Full module set is required for GO; a lone policy result is incomplete (missing module outputs).
    assert decide({"policy_compliance": {"status": "unavailable", "findings": []}})["verdict"] == "FLAG"
    assert decide({"policy_compliance": {"status": "completed", "findings": []}})["verdict"] == "FLAG"
    full = {name: {"status": "completed", "findings": [], "capabilities_unavailable": []}
            for name, _ in PIPELINE}
    assert decide(full)["verdict"] == "GO"
    full["x"] = {"status": "demo"}
    assert decide(full)["verdict"] == "FLAG"
