from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.dependencies import CurrentContext, get_current_context, require_roles
from app.core.exceptions import OriginXError
from app.database.connection import get_db
from app.database.models import AnalysisJob, Asset, AuditLog, PublicationRecord, Review
from app.graph.provenance_engine import add_edge, add_node, build_react_flow_graph
from app.services.audit_service import record_audit

router = APIRouter(prefix="/provenance", tags=["provenance"])


@router.get("/{asset_id}")
def get_provenance_graph(
    asset_id: str,
    relation: str = Query(default=""),
    depth: int = Query(default=3, ge=1, le=10),
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    asset = db.query(Asset).filter(Asset.id == asset_id, Asset.org_id == ctx.org_id).first()
    if not asset:
        raise OriginXError(404, "asset_not_found", "Asset not found.")
    graph = build_react_flow_graph(db, ctx.org_id, asset_id, relation_filter=relation)
    graph["depth"] = depth
    return {"data": graph}


@router.get("/{asset_id}/history")
def get_provenance_history(
    asset_id: str,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    asset = db.query(Asset).filter(Asset.id == asset_id, Asset.org_id == ctx.org_id).first()
    if not asset:
        raise OriginXError(404, "asset_not_found", "Asset not found.")
    logs = (
        db.query(AuditLog)
        .filter(AuditLog.org_id == ctx.org_id, AuditLog.resource_id == asset_id)
        .order_by(AuditLog.created_at.desc())
        .all()
    )
    return {
        "data": [
            {
                "id": l.id,
                "action": l.action,
                "actor_id": l.actor_id,
                "details": l.details,
                "created_at": l.created_at.isoformat(),
            }
            for l in logs
        ]
    }


@router.post("/{asset_id}/publish")
def publish_asset(
    asset_id: str,
    ctx: CurrentContext = Depends(require_roles("admin", "publisher")),
    db: Session = Depends(get_db),
):
    asset = db.query(Asset).filter(Asset.id == asset_id, Asset.org_id == ctx.org_id).first()
    if not asset:
        raise OriginXError(404, "asset_not_found", "Asset not found.")

    latest_job = (
        db.query(AnalysisJob)
        .filter(
            AnalysisJob.asset_id == asset.id,
            AnalysisJob.org_id == ctx.org_id,
            AnalysisJob.status == "completed",
        )
        .order_by(AnalysisJob.completed_at.desc())
        .first()
    )
    if not latest_job or not latest_job.decision:
        raise OriginXError(400, "analysis_required", "Asset must have a completed compliance analysis before publishing.")

    if latest_job.decision == "BLOCK":
        raise OriginXError(403, "publication_blocked", "Asset decision is BLOCK and must never be published.")

    approved_review = None
    if latest_job.decision == "FLAG":
        approved_review = (
            db.query(Review)
            .filter(
                Review.analysis_id == latest_job.id,
                Review.org_id == ctx.org_id,
                Review.status == "approved",
            )
            .first()
        )
        if not approved_review:
            raise OriginXError(
                403,
                "human_review_required",
                "FLAG decision requires an authorized human review approval before publication.",
            )

    now = datetime.now(timezone.utc)
    asset.published = True
    asset.published_at = now
    asset.status = "published"

    pub = PublicationRecord(
        org_id=ctx.org_id,
        asset_id=asset.id,
        analysis_id=latest_job.id,
        published_by=ctx.user.id,
        decision_at_publish=latest_job.decision,
        review_id=approved_review.id if approved_review else None,
    )
    db.add(pub)
    node = add_node(
        db,
        org_id=ctx.org_id,
        asset_id=asset.id,
        node_type="publication",
        label=f"Published ({latest_job.decision})",
        metadata={"published_by": ctx.user.id, "review_id": pub.review_id},
    )
    record_audit(
        db,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="asset.publish",
        resource_type="asset",
        resource_id=asset.id,
        details={"decision": latest_job.decision, "publication_id": pub.id},
    )
    db.commit()
    return {
        "data": {
            "published": True,
            "asset_id": asset.id,
            "publication_id": pub.id,
            "decision": latest_job.decision,
            "published_at": now.isoformat(),
            "provenance_node_id": node.id,
        }
    }
