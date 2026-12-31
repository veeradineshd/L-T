"""Interface for document AI-content analysis (capability: document_ai_content_analysis).

Input contract
    text: UTF-8 plain text extracted from the document (see extract_text). Only the first MAX_CHARS characters are
    passed. Documents whose text cannot be extracted are never sent to an adapter.

Output contract (dict)
    ai_probability: finite float in [0, 1] (not a boolean). Probability that the text was AI-generated under the
                    adapter's own model. Required.
    uncertainty:    finite float in [0, 1], or explicit None. Required as a key; None is the only non-numeric value.
    calibrated:     bool, required. Only a True value can complete the capability, and only together with the
                    validation evidence checked at registration (see below).
    label:          optional; when present must be "ai" or "human".
    model_name, model_version: optional; when present they must match the adapter.

Registration requirements (class attribute ``metadata``, checked by validate_adapter_class and resolve_document_adapter)
    Identity:     model_name, model_version (non-empty strings), model_source, model_licence (stated, not unknown).
    Media:        supported_formats (non-empty list, a subset of the formats text extraction supports).
    Contract:     input_spec and output_spec (mappings). output_spec.fields must list ai_probability, uncertainty and
                  calibrated.
    Validation:   validation_report = {"id": str, "file": str, "sha256": 64 hex characters}. The file must sit beside
                  the model file, and its SHA-256 must equal the stated value. Its presence and checksum are verified
                  at registration.
                  validation_data = {"description": str, "n_samples": int >= 1, "report_id": str}.
                  training_data: a non-empty description.
    Calibration:  calibration = {"method": str, "report_id": str, "validated": True}. report_id must equal the
                  validation report's id, so calibration is tied to evidence that was checked. A bare flag is not
                  enough on its own.
    Metrics:      evaluation_metrics: a non-empty mapping from a named metric (accuracy, precision, recall, f1, auroc,
                  ece, brier) to a finite number in [0, 1]. These values must be measured by the adapter's authors. This
                  module never supplies or estimates them.
    Limitations:  known_limitations: a non-empty list of strings.
    Status:       validation_status must be "validated".

Registration result
    An adapter is used only when it is in REGISTERED, its name is configured with DOCUMENT_ADAPTER, the model file
    exists, its metadata and validation report pass every check above, and it loads. Otherwise no adapter is returned,
    with a reason. Keyword matching or metadata checks are never used as a substitute for an AI-authorship detector.

This version registers no adapter. A detector is never executed, and the capability reports unavailable.
"""
import hashlib
import math
import re
from abc import ABC, abstractmethod
from pathlib import Path

MAX_CHARS = 20000
SUPPORTED_FORMATS = ("pdf",)  # the formats extract_text can read
LABELS = ("ai", "human")
METRIC_NAMES = ("accuracy", "precision", "recall", "f1", "auroc", "ece", "brier")
SHA256 = re.compile(r"^[0-9a-f]{64}$")
REQUIRED_KEYS = ("model_name", "model_version", "model_source", "model_licence", "supported_formats", "input_spec",
                 "output_spec", "training_data", "validation_data", "validation_report", "calibration",
                 "evaluation_metrics", "known_limitations", "validation_status")


class DocumentAIAdapter(ABC):
    name: str = ""
    version: str = ""
    validation: dict = {}
    metadata: dict = {}

    def __init__(self, model_path: str):
        self.model_path = model_path

    @abstractmethod
    def predict(self, text: str) -> dict:
        """Return the output contract above. Must not be called with text longer than MAX_CHARS."""


REGISTERED: dict[str, type[DocumentAIAdapter]] = {}


def _finite_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _in_unit_range(value) -> bool:
    return _finite_number(value) and 0.0 <= value <= 1.0


def _nonempty_str(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def validate_adapter_class(cls) -> list[str]:
    """Structural and type checks on an adapter class. An empty list means the metadata is well formed.

    This does not read the validation report file; resolve_document_adapter does that with the model directory.
    """
    errors: list[str] = []
    if not _nonempty_str(getattr(cls, "name", None)) or not _nonempty_str(getattr(cls, "version", None)):
        errors.append("adapter name and version must be non-empty strings")
    meta = getattr(cls, "metadata", None)
    if not isinstance(meta, dict):
        return errors + ["adapter metadata is missing or is not a mapping"]
    missing = [k for k in REQUIRED_KEYS if k not in meta]
    if missing:
        return errors + [f"metadata key(s) missing: {', '.join(missing)}"]

    for key in ("model_name", "model_version", "model_source", "training_data"):
        if not _nonempty_str(meta[key]):
            errors.append(f"metadata '{key}' must be a non-empty string")
    if not _nonempty_str(meta["model_licence"]) or meta["model_licence"].strip().lower() in ("unknown", "none"):
        errors.append("metadata 'model_licence' must state a real licence")
    if meta["model_name"] != cls.name or meta["model_version"] != cls.version:
        errors.append("metadata model_name and model_version must match the adapter's name and version")

    formats = meta["supported_formats"]
    if not (isinstance(formats, list) and formats and all(isinstance(f, str) for f in formats)
            and set(formats) <= set(SUPPORTED_FORMATS)):
        errors.append("supported_formats must be a non-empty list of formats that text extraction supports")
    if not isinstance(meta["input_spec"], dict) or not meta["input_spec"]:
        errors.append("input_spec must be a non-empty mapping")
    output = meta["output_spec"]
    fields = output.get("fields") if isinstance(output, dict) else None
    if not isinstance(fields, list) or not all(isinstance(field, str) and field.strip() for field in fields):
        errors.append("output_spec.fields must be a list of non-empty strings")
    elif not {"ai_probability", "uncertainty", "calibrated"} <= set(fields):
        errors.append("output_spec.fields must list ai_probability, uncertainty and calibrated")

    report = meta["validation_report"]
    if not (isinstance(report, dict) and _nonempty_str(report.get("id")) and _nonempty_str(report.get("file"))
            and isinstance(report.get("sha256"), str) and SHA256.match(report["sha256"])):
        errors.append("validation_report must give an id, a file name and a 64-character SHA-256")

    data = meta["validation_data"]
    if not (isinstance(data, dict) and _nonempty_str(data.get("description")) and _nonempty_str(data.get("report_id"))
            and isinstance(data.get("n_samples"), int) and not isinstance(data.get("n_samples"), bool)
            and data["n_samples"] >= 1):
        errors.append("validation_data must give a description, a report_id and an integer n_samples >= 1")
    elif isinstance(report, dict) and data.get("report_id") != report.get("id"):
        errors.append("validation_data.report_id must match validation_report.id")

    cal = meta["calibration"]
    if not (isinstance(cal, dict) and _nonempty_str(cal.get("method")) and cal.get("validated") is True
            and _nonempty_str(cal.get("report_id"))):
        errors.append("calibration must name its method, report its report_id and state validated: true")
    elif isinstance(report, dict) and cal.get("report_id") != report.get("id"):
        errors.append("calibration.report_id must match validation_report.id")

    metrics = meta["evaluation_metrics"]
    if not isinstance(metrics, dict) or not metrics:
        errors.append("evaluation_metrics must be a non-empty mapping")
    else:
        for name, value in metrics.items():
            if name not in METRIC_NAMES:
                errors.append(f"evaluation metric '{name}' is not a recognised metric name")
            elif not _in_unit_range(value):
                errors.append(f"evaluation metric '{name}' must be a finite number in [0, 1]")

    if not isinstance(meta["known_limitations"], list) or not all(_nonempty_str(x) for x in meta["known_limitations"]) \
            or not meta["known_limitations"]:
        errors.append("known_limitations must be a non-empty list of strings")
    if meta["validation_status"] != "validated":
        errors.append("validation_status must be 'validated'")
    return errors


def _report_errors(cls, model_path: str) -> list[str]:
    """The validation report must exist beside the model file and match its stated SHA-256."""
    report = cls.metadata["validation_report"]
    path = Path(model_path).parent / report["file"]
    if Path(report["file"]).name != report["file"]:
        return ["validation_report.file must be a file name, not a path"]
    if not path.is_file():
        return [f"validation report '{report['file']}' is not present beside the model"]
    try:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return ["validation report could not be read"]
    if digest != report["sha256"]:
        return ["validation report checksum does not match the stated SHA-256"]
    return []


def validate_output(result, adapter) -> list[str]:
    """Check one inference result against the output contract. An empty list means the output is accepted."""
    if not isinstance(result, dict):
        return ["output is not a mapping"]
    errors: list[str] = []
    for key in ("ai_probability", "uncertainty", "calibrated"):
        if key not in result:
            errors.append(f"missing required output field '{key}'")
    if "ai_probability" in result and not _in_unit_range(result["ai_probability"]):
        errors.append("ai_probability must be a finite number in [0, 1] (booleans are not accepted)")
    if "uncertainty" in result and result["uncertainty"] is not None and not _in_unit_range(result["uncertainty"]):
        errors.append("uncertainty must be None or a finite number in [0, 1]")
    if "calibrated" in result and not isinstance(result["calibrated"], bool):
        errors.append("calibrated must be a boolean")
    if "label" in result and result["label"] not in LABELS:
        errors.append("label is not an allowed category")
    for key, expected in (("model_name", adapter.name), ("model_version", adapter.version)):
        if key in result and result[key] != expected:
            errors.append(f"{key} in the output does not match the adapter")
    return errors


def resolve_document_adapter(adapter: str, model_path: str) -> tuple[DocumentAIAdapter | None, str | None]:
    """Return (adapter, None) when a validated adapter is ready, else (None, reason)."""
    if not adapter:
        return None, "No document adapter is configured"
    cls = REGISTERED.get(adapter)
    if cls is None:
        return None, "The configured document adapter is not registered"
    if not model_path or not Path(model_path).is_file():
        return None, "The document model file is not present"
    problems = validate_adapter_class(cls)
    if not problems:  # the report check reads metadata that must already be well formed
        problems = _report_errors(cls, model_path)
    if problems:
        return None, "The document adapter failed registration checks: " + "; ".join(problems)
    try:
        instance = cls(model_path)
    except Exception as exc:  # a model that cannot be loaded is unavailable, never a pass
        return None, f"The document model could not be loaded ({type(exc).__name__})"
    return instance, None


def load_document_adapter(adapter: str, model_path: str) -> DocumentAIAdapter | None:
    """Return a ready adapter, or None when nothing validated is configured. Never raises for a missing adapter."""
    return resolve_document_adapter(adapter, model_path)[0]


def extract_text(path: str) -> str | None:
    """Plain text for supported types, or None. Unsupported types are reported as unavailable, not guessed."""
    if not path.lower().endswith(".pdf"):
        return None
    try:
        from pypdf import PdfReader
        text = "\n".join((page.extract_text() or "") for page in PdfReader(path).pages)
    except Exception:  # a corrupt or encrypted PDF is an extraction failure, not a pass
        return None
    return text.strip()[:MAX_CHARS] or None
