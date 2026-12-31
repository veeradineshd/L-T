from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.dependencies import CurrentContext, get_current_context, require_roles
from app.core.exceptions import OriginXError
from app.database.connection import get_db
from app.database.models import PolicyDefinition, PolicyEvaluation
from app.modules.policy_compliance.engine import compute_policy_checksum, evaluate_policy_rules
from app.services.audit_service import record_audit
from app.services.policy_service import ensure_default_policies

router = APIRouter(prefix="/policies", tags=["policies"])


class PolicyCreateRequest(BaseModel):
    code: str
    name: str
    region: str = "organisation"
    version: str = "1.0.0"
    rules: Dict[str, Any]
    rego_source: Optional[str] = None
    is_illustrative: bool = False


class PolicyUpdateRequest(BaseModel):
    name: Optional[str] = None
    rules: Optional[Dict[str, Any]] = None
    rego_source: Optional[str] = None
    is_active: Optional[bool] = None


class PolicyEvaluateRequest(BaseModel):
    facts: Dict[str, Any]


def _serialize(p: PolicyDefinition) -> dict:
    return {
        "id": p.id,
        "org_id": p.org_id,
        "code": p.code,
        "name": p.name,
        "region": p.region,
        "version": p.version,
        "is_illustrative": p.is_illustrative,
        "is_active": p.is_active,
        "rules": p.rules,
        "rego_source": p.rego_source,
        "checksum": p.checksum,
        "created_at": p.created_at.isoformat(),
    }


@router.get("")
def list_policies(
    region: Optional[str] = Query(default=None),
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    ensure_default_policies(db, ctx.org_id)
    db.commit()
    q = db.query(PolicyDefinition).filter(PolicyDefinition.org_id == ctx.org_id)
    if region:
        q = q.filter(PolicyDefinition.region == region.lower())
    items = q.order_by(PolicyDefinition.region.asc(), PolicyDefinition.name.asc()).all()
    return {"data": [_serialize(p) for p in items]}


@router.get("/{policy_id}")
def get_policy(
    policy_id: str,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    p = db.query(PolicyDefinition).filter(PolicyDefinition.id == policy_id, PolicyDefinition.org_id == ctx.org_id).first()
    if not p:
        raise OriginXError(404, "policy_not_found", "Policy not found.")
    return {"data": _serialize(p)}


@router.post("")
def create_policy(
    body: PolicyCreateRequest,
    ctx: CurrentContext = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    checksum = compute_policy_checksum(body.rules, body.rego_source)
    p = PolicyDefinition(
        org_id=ctx.org_id,
        code=body.code.strip(),
        name=body.name.strip(),
        region=body.region.lower(),
        version=body.version,
        is_illustrative=body.is_illustrative,
        is_active=True,
        rules=body.rules,
        rego_source=body.rego_source,
        checksum=checksum,
    )
    db.add(p)
    record_audit(
        db,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="policy.create",
        resource_type="policy",
        resource_id=p.id,
        details={"code": p.code, "version": p.version, "checksum": checksum},
    )
    db.commit()
    return {"data": _serialize(p)}


@router.put("/{policy_id}")
def update_policy(
    policy_id: str,
    body: PolicyUpdateRequest,
    ctx: CurrentContext = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    p = db.query(PolicyDefinition).filter(PolicyDefinition.id == policy_id, PolicyDefinition.org_id == ctx.org_id).first()
    if not p:
        raise OriginXError(404, "policy_not_found", "Policy not found.")
    if body.name is not None:
        p.name = body.name
    if body.rules is not None:
        p.rules = body.rules
    if body.rego_source is not None:
        p.rego_source = body.rego_source
    if body.is_active is not None:
        p.is_active = body.is_active
    p.checksum = compute_policy_checksum(p.rules, p.rego_source)
    record_audit(
        db,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="policy.update",
        resource_type="policy",
        resource_id=p.id,
        details={"checksum": p.checksum},
    )
    db.commit()
    return {"data": _serialize(p)}


@router.post("/{policy_id}/evaluate")
def evaluate_policy(
    policy_id: str,
    body: PolicyEvaluateRequest,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    p = db.query(PolicyDefinition).filter(PolicyDefinition.id == policy_id, PolicyDefinition.org_id == ctx.org_id).first()
    if not p:
        raise OriginXError(404, "policy_not_found", "Policy not found.")
    outcome, violations, warnings, engine = evaluate_policy_rules(p.rules, body.facts, p.rego_source)
    ev = PolicyEvaluation(
        org_id=ctx.org_id,
        policy_id=p.id,
        outcome=outcome,
        violations=violations,
        warnings=warnings,
        facts=body.facts,
        policy_checksum=p.checksum,
        engine=engine,
    )
    db.add(ev)
    db.commit()
    return {
        "data": {
            "evaluation_id": ev.id,
            "policy_id": p.id,
            "policy_code": p.code,
            "policy_version": p.version,
            "policy_checksum": p.checksum,
            "engine": engine,
            "outcome": outcome,
            "violations": violations,
            "warnings": warnings,
        }
    }
