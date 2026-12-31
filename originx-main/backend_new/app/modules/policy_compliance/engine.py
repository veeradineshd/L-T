from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, List, Optional, Tuple

import httpx

from app.core.config import get_settings


def compute_policy_checksum(rules: Any, rego_source: Optional[str] = None) -> str:
    payload = json.dumps({"rules": rules, "rego": rego_source or ""}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def evaluate_policy_rules(
    rules: Dict[str, Any],
    facts: Dict[str, Any],
    rego_source: Optional[str] = None,
) -> Tuple[str, List[Dict[str, Any]], List[Dict[str, Any]], str]:
    """Module 7: Policy-as-Code Evaluator.

    Uses external OPA HTTP endpoint if `OPA_ENABLED=true` and `OPA_URL` is set;
    otherwise executes the deterministic embedded rule engine.
    Returns: (outcome, violations, warnings, engine_name)
    """
    settings = get_settings()
    if settings.opa_enabled and settings.opa_url:
        try:
            resp = httpx.post(
                settings.opa_url.rstrip("/") + "/v1/data/originx/compliance",
                json={"input": {"facts": facts, "rules": rules}},
                timeout=3.0,
            )
            if resp.status_code == 200:
                result = resp.json().get("result", {})
                outcome = result.get("decision", "FLAG")
                violations = result.get("violations", [])
                warnings = result.get("warnings", [])
                return outcome, violations, warnings, "opa_http"
        except Exception:
            pass  # Fall back cleanly to embedded rule engine

    violations: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []

    checks = rules.get("checks", []) if isinstance(rules, dict) else []
    for check in checks:
        cid = check.get("id", "unnamed_check")
        field = check.get("field")
        op = check.get("operator", "eq")
        expected = check.get("value")
        action = str(check.get("on_fail", "FLAG")).upper()
        message = check.get("message", f"Policy check '{cid}' did not pass.")

        actual = _resolve_field(facts, field) if field else None
        passed = _evaluate_condition(actual, op, expected)
        if not passed:
            item = {
                "check_id": cid,
                "field": field,
                "operator": op,
                "expected": expected,
                "actual": actual,
                "message": message,
                "action": action,
            }
            if action == "BLOCK":
                violations.append(item)
            else:
                warnings.append(item)

    if violations:
        outcome = "BLOCK"
    elif warnings:
        outcome = "FLAG"
    else:
        outcome = "GO"

    return outcome, violations, warnings, "embedded_policy_engine"


def _resolve_field(facts: Dict[str, Any], dotted: str) -> Any:
    cur: Any = facts
    for part in dotted.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur


def _evaluate_condition(actual: Any, op: str, expected: Any) -> bool:
    if op == "eq":
        return actual == expected
    if op == "neq":
        return actual != expected
    if op == "max":
        try:
            return actual is not None and float(actual) <= float(expected)
        except (TypeError, ValueError):
            return False
    if op == "min":
        try:
            return actual is not None and float(actual) >= float(expected)
        except (TypeError, ValueError):
            return False
    if op == "is_false":
        return actual is False or actual == 0 or actual is None
    if op == "is_true":
        return actual is True
    return True
