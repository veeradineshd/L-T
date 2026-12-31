from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List


@dataclass
class DecisionOutcome:
    decision: str  # GO | FLAG | BLOCK
    reason: str
    policy_version: str
    details: Dict[str, Any]


def compute_compliance_decision(
    module_results: List[Dict[str, Any]],
    policy_outcome: str,
    policy_violations: List[Dict[str, Any]],
    policy_warnings: List[Dict[str, Any]],
    policy_version: str,
    mandatory_modules: List[str] | None = None,
) -> DecisionOutcome:
    """Centralized GO / FLAG / BLOCK Decision Engine.

    Rules:
    - Never averages AI confidence scores.
    - Never relies on a single AI detector.
    - BLOCK if any mandatory policy violation exists.
    - FLAG if any module is unavailable/error/incomplete, or policy emits warnings.
    - GO only when all applicable mandatory checks completed and policy passed.
    """
    mandatory = set(
        mandatory_modules
        or [
            "metadata_forensics",
            "rights_radar",
            "identity_consent",
            "memorization_probe",
        ]
    )

    by_name = {m["module_name"]: m for m in module_results}
    unavailable_modules = [m["module_name"] for m in module_results if m.get("status") == "unavailable"]
    error_modules = [m["module_name"] for m in module_results if m.get("status") == "error"]
    missing_mandatory = [name for name in sorted(mandatory) if by_name.get(name, {}).get("status") != "completed"]

    high_severity = [
        {"module": m["module_name"], "severity": m["severity"], "summary": m["summary"]}
        for m in module_results
        if m.get("severity") in {"high", "critical"}
    ]

    details = {
        "policy_outcome": policy_outcome,
        "policy_violations": policy_violations,
        "policy_warnings": policy_warnings,
        "unavailable_modules": unavailable_modules,
        "error_modules": error_modules,
        "missing_mandatory_modules": missing_mandatory,
        "high_severity_findings": high_severity,
        "averaging_used": False,
    }

    if policy_outcome == "BLOCK" or policy_violations:
        return DecisionOutcome(
            decision="BLOCK",
            reason=(
                f"Blocked due to {len(policy_violations)} mandatory policy violation(s). "
                "Content must not be published."
            ),
            policy_version=policy_version,
            details=details,
        )

    flag_reasons: List[str] = []
    if policy_warnings:
        flag_reasons.append(f"{len(policy_warnings)} policy warning(s)")
    if missing_mandatory:
        flag_reasons.append(f"incomplete mandatory module(s): {', '.join(missing_mandatory)}")
    if error_modules:
        flag_reasons.append(f"error in module(s): {', '.join(error_modules)}")
    if unavailable_modules:
        flag_reasons.append(f"unavailable model/module(s): {', '.join(unavailable_modules)}")
    if high_severity:
        flag_reasons.append(f"{len(high_severity)} high-severity finding(s)")

    if flag_reasons or policy_outcome == "FLAG":
        reason = "Flagged for authorized human review: " + "; ".join(flag_reasons or ["policy returned FLAG"])
        return DecisionOutcome(
            decision="FLAG",
            reason=reason,
            policy_version=policy_version,
            details=details,
        )

    return DecisionOutcome(
        decision="GO",
        reason="All mandatory checks completed and configured policy requirements passed.",
        policy_version=policy_version,
        details=details,
    )
