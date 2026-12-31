import uuid
from fastapi import APIRouter, Depends
from app.core.dependencies import Context, context, require
from app.core.exceptions import Conflict
from app.database.models import Decision, Review
from app.schemas.analysis import ReviewCreate
from app.services.notification_service import record

router = APIRouter(prefix="/reviews", tags=["reviews"])


def out(r: Review) -> dict:
    return {"id": str(r.id), "decision_id": str(r.decision_id), "outcome": r.outcome, "comments": r.comments,
            "reviewer_id": str(r.reviewer_id), "created_at": r.created_at.isoformat()}


@router.post("", status_code=201)
def create(body: ReviewCreate, ctx: Context = Depends(require("reviewer"))):
    """Adds a review. The original decision and evidence are never changed."""
    decisions = ctx.repo.all(Decision, Decision.job_id == body.analysis_id)
    if not decisions:
        raise Conflict("Analysis has no decision to review")
    review = ctx.repo.add(Review, decision_id=decisions[-1].id, reviewer_id=ctx.user_id,
                          outcome=body.outcome, comments=body.comments)
    record(ctx.repo, ctx.user_id, "review.recorded", "review", review.id, {"outcome": body.outcome})
    return {"success": True, "data": out(review)}


@router.get("")
def list_reviews(ctx: Context = Depends(context)):
    return {"success": True, "data": [out(r) for r in ctx.repo.all(Review)]}
