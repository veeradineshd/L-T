import uuid
from fastapi import APIRouter, Depends, Header
from app.core.dependencies import Context, Paging, context, require
from app.database.models import Decision, Job, ModuleResult, Review
from app.schemas.analysis import AnalysisCreate, AnalysisResultsOut, JobOut
from app.services.publication import publication_state
from app.schemas.asset import Envelope
from app.services import analysis_service
from app.workers import job_manager

router = APIRouter(prefix="/analysis", tags=["analysis"])
analyst = require("analyst")


@router.post("", status_code=202, response_model=Envelope[JobOut])
def create(body: AnalysisCreate, idempotency_key: str | None = Header(None, max_length=100),
           ctx: Context = Depends(analyst)):
    job = analysis_service.create_job(ctx, body.asset_id, body.region, body.declared.model_dump(), idempotency_key)
    ctx.db.commit()  # the worker must be able to see the row
    if job.status == "queued":
        job_manager.dispatch(job.id)
    return {"data": job}


@router.get("", response_model=Envelope[list[JobOut]])
def jobs(status: str | None = None, asset_id: uuid.UUID | None = None, paging: Paging = Depends(),
         ctx: Context = Depends(context)):
    where = [c for c in (status and Job.status == status, asset_id and Job.asset_id == asset_id) if c is not None]
    items, meta = ctx.repo.page(Job, *where, page=paging.page, page_size=paging.page_size)
    return {"data": items, "meta": meta}


@router.get("/{analysis_id}", response_model=Envelope[JobOut])
def get(analysis_id: uuid.UUID, ctx: Context = Depends(context)):
    return {"data": ctx.repo.get(Job, analysis_id)}


@router.get("/{analysis_id}/status")
def status(analysis_id: uuid.UUID, ctx: Context = Depends(context)):
    job = ctx.repo.get(Job, analysis_id)
    modules = {m.module: m.status for m in ctx.repo.all(ModuleResult, ModuleResult.job_id == job.id)}
    return {"success": True, "data": {"id": str(job.id), "status": job.status, "progress": job.progress,
                                      "modules": modules, "error": job.error}}


@router.get("/{analysis_id}/results", response_model=Envelope[AnalysisResultsOut])
def results(analysis_id: uuid.UUID, ctx: Context = Depends(context)):
    """Module results and the decision. The decision carries the automated verdict, the latest review status and
    whether publication is authorised. The automated verdict is never changed by a review."""
    job = ctx.repo.get(Job, analysis_id)
    modules = ctx.repo.all(ModuleResult, ModuleResult.job_id == job.id)
    decisions = ctx.repo.all(Decision, Decision.job_id == job.id)
    decision = None
    if decisions:
        latest = decisions[-1]
        state = publication_state(latest.verdict, ctx.repo.all(Review, Review.decision_id == latest.id))
        decision = {"id": str(latest.id), **latest.details, **state}
    return {"success": True, "data": {
        "analysis_id": str(job.id), "status": job.status, "modules": {m.module: m.output for m in modules},
        "decision": decision}}


@router.post("/{analysis_id}/cancel", response_model=Envelope[JobOut])
def cancel(analysis_id: uuid.UUID, ctx: Context = Depends(analyst)):
    return {"data": analysis_service.cancel(ctx, analysis_id)}
