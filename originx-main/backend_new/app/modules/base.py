from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Optional


@dataclass
class ModuleResult:
    module_name: str
    status: str  # completed | unavailable | error | skipped
    severity: str = "info"  # info | low | medium | high | critical
    confidence: Optional[float] = None
    model_id: Optional[str] = None
    model_version: Optional[str] = None
    method: str = "heuristic"  # heuristic | validated_model | rule | cryptographic | unavailable
    summary: str = ""
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
