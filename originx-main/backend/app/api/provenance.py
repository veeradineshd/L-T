import uuid
from fastapi import APIRouter, Depends, Query
from app.core.dependencies import Context, context, require
from app.core.exceptions import Conflict
from app.database.models import Decision, Review
from app.schemas.asset import Envelope
from app.schemas.provenance import Graph, Lineage
from app.services import asset_service, provenance_service as graph
from app.services.publication import publication_state
from app.services.notification_service import record

router = APIRouter(prefix="/provenance", tags=["provenance"])


@router.get("/{asset_id}", response_model=Envelope[Graph])
def get(asset_id: uuid.UUID, relation: str | None = None, depth: int = Query(3, ge=1, le=6),
        ctx: Context = Depends(context)):
    asset_service.get_asset(ctx, asset_id)
    return {"data": graph.react_flow(graph.around(ctx.repo, asset_id, relation, depth))}


@router.get("/{asset_id}/lineage", response_model=Envelope[Lineage])
def lineage(asset_id: uuid.UUID, ctx: Context = Depends(context)):
    asset_service.get_asset(ctx, asset_id)
    return {"data": graph.lineage(ctx.repo, asset_id)}


@router.get("/{asset_id}/history")
def history(asset_id: uuid.UUID, ctx: Context = Depends(context)):
    asset_service.get_asset(ctx, asset_id)
    g = graph.around(ctx.repo, asset_id)
    rows = [{"source": u, "target": v, **d} for u, v, d in g.edges(data=True)]
    return {"success": True, "data": sorted(rows, key=lambda r: r["created_at"])}


@router.get("/{asset_id}/export")
def export(asset_id: uuid.UUID, ctx: Context = Depends(context)):
    asset_service.get_asset(ctx, asset_id)
    g = graph.around(ctx.repo, asset_id, depth=6)
    return {"success": True, "data": {"asset_id": str(asset_id), **graph.react_flow(g)}}


@router.post("/{asset_id}/publish")
def publish(asset_id: uuid.UUID, ctx: Context = Depends(require("publisher"))):
    """The pre-publication gate: GO, or FLAG approved by a reviewer. BLOCK is never publishable.
    The decision is the same one the results endpoint reports (publication_state)."""
    asset = asset_service.get_asset(ctx, asset_id)
    decisions = ctx.repo.all(Decision, Decision.asset_id == asset.id)
    if not decisions:
        raise Conflict("Asset has not been analysed")
    latest = decisions[-1]
    state = publication_state(latest.verdict, ctx.repo.all(Review, Review.decision_id == latest.id))
    if not state["publication_authorized"]:
        raise Conflict("Publication gate is closed", {"verdict": latest.verdict, "review": state["review_status"],
                                                      "reason": state["publication_reason"]})
    published = graph.node(ctx.repo, "published_asset", f"published:{asset.id}", asset.filename)
    graph.edge(ctx.repo, graph.asset_node(ctx.repo, asset), "PUBLISHED_AS", published, latest.job_id)
    record(ctx.repo, ctx.user_id, "asset.published", "asset", asset.id)
    return {"success": True, "data": {"published": True, "decision_id": str(latest.id)}}
