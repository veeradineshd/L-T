from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.dependencies import CurrentContext, get_current_context, require_roles
from app.core.exceptions import OriginXError
from app.database.connection import get_db
from app.database.models import AnalysisJob, Review
from app.services.audit_service import record_audit

router = APIRouter(prefix="/reviews", tags=["reviews"])


class ReviewCreateRequest(BaseModel):
    analysis_id: str
    status: str = "approved"  # pending | approved | rejected
    notes: Optional[str] = None


class ReviewUpdateRequest(BaseModel):
    status: str
    notes: Optional[str] = None


def _serialize(r: Review) -> dict:
    return {
        "id": r.id,
        "analysis_id": r.analysis_id,
        "asset_id": r.asset_id,
        "reviewer_id": r.reviewer_id,
        "status": r.status,
        "notes": r.notes,
        "created_at": r.created_at.isoformat(),
        "updated_at": r.updated_at.isoformat(),
    }


@router.get("")
def list_reviews(
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    items = (
        db.query(Review)
        .filter(Review.org_id == ctx.org_id)
        .order_by(Review.created_at.desc())
        .all()
    )
    return {"data": [_serialize(r) for r in items]}


@router.post("")
def create_review(
    body: ReviewCreateRequest,
    ctx: CurrentContext = Depends(require_roles("admin", "reviewer")),
    db: Session = Depends(get_db),
):
    job = db.query(AnalysisJob).filter(AnalysisJob.id == body.analysis_id, AnalysisJob.org_id == ctx.org_id).first()
    if not job:
        raise OriginXError(404, "analysis_not_found", "Analysis job not found.")
    if body.status not in {"pending", "approved", "rejected"}:
        raise OriginXError(400, "invalid_status", "Status must be pending, approved, or rejected.")

    review = Review(
        org_id=ctx.org_id,
        analysis_id=job.id,
        asset_id=job.asset_id,
        reviewer_id=ctx.user.id,
        status=body.status,
        notes=body.notes,
    )
    db.add(review)
    record_audit(
        db,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="review.create",
        resource_type="review",
        resource_id=review.id,
        details={"analysis_id": job.id, "status": review.status},
    )
    db.commit()
    return {"data": _serialize(review)}


@router.put("/{review_id}")
def update_review(
    review_id: str,
    body: ReviewUpdateRequest,
    ctx: CurrentContext = Depends(require_roles("admin", "reviewer")),
    db: Session = Depends(get_db),
):
    review = db.query(Review).filter(Review.id == review_id, Review.org_id == ctx.org_id).first()
    if not review:
        raise OriginXError(404, "review_not_found", "Review not found.")
    if body.status not in {"pending", "approved", "rejected"}:
        raise OriginXError(400, "invalid_status", "Status must be pending, approved, or rejected.")
    review.status = body.status
    if body.notes is not None:
        review.notes = body.notes
    review.reviewer_id = ctx.user.id
    record_audit(
        db,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="review.update",
        resource_type="review",
        resource_id=review.id,
        details={"status": review.status},
    )
    db.commit()
    return {"data": _serialize(review)}
