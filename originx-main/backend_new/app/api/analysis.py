from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.dependencies import CurrentContext, get_current_context
from app.core.exceptions import OriginXError
from app.database.connection import get_db
from app.database.models import AnalysisJob, Asset, ModuleFinding
from app.services.audit_service import record_audit
from app.workers.analysis_worker import execute_analysis_job

router = APIRouter(prefix="/analysis", tags=["analysis"])


class CreateAnalysisRequest(BaseModel):
    asset_id: str
    region: str = "india"
    intended_use: str = "editorial"
    modules: Optional[List[str]] = None


def _serialize_job(job: AnalysisJob) -> dict:
    return {
        "id": job.id,
        "org_id": job.org_id,
        "asset_id": job.asset_id,
        "status": job.status,
        "progress": job.progress,
        "region": job.region,
        "intended_use": job.intended_use,
        "decision": job.decision,
        "decision_reason": job.decision_reason,
        "decision_details": job.decision_details,
        "policy_version": job.policy_version,
        "error_message": job.error_message,
        "created_at": job.created_at.isoformat(),
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "completed_at": job.completed_at.isoformat() if job.completed_at else None,
    }


def _serialize_finding(f: ModuleFinding) -> dict:
    return {
        "id": f.id,
        "module_name": f.module_name,
        "status": f.status,
        "severity": f.severity,
        "confidence": f.confidence,
        "model_id": f.model_id,
        "model_version": f.model_version,
        "method": f.method,
        "summary": f.summary,
        "details": f.details,
        "created_at": f.created_at.isoformat(),
    }


@router.post("")
def create_analysis(
    body: CreateAnalysisRequest,
    background_tasks: BackgroundTasks,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    asset = db.query(Asset).filter(Asset.id == body.asset_id, Asset.org_id == ctx.org_id).first()
    if not asset:
        raise OriginXError(404, "asset_not_found", "Asset not found.")

    job = AnalysisJob(
        org_id=ctx.org_id,
        asset_id=asset.id,
        created_by=ctx.user.id,
        status="queued",
        progress=0,
        region=body.region or "india",
        intended_use=body.intended_use or "editorial",
        requested_modules=body.modules,
    )
    db.add(job)
    record_audit(
        db,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="analysis.created",
        resource_type="analysis",
        resource_id=job.id,
        details={"asset_id": asset.id, "region": job.region, "intended_use": job.intended_use},
    )
    db.commit()
    background_tasks.add_task(execute_analysis_job, job.id)
    return {"data": _serialize_job(job)}


@router.get("")
def list_analyses(
    asset_id: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    q = db.query(AnalysisJob).filter(AnalysisJob.org_id == ctx.org_id)
    if asset_id:
        q = q.filter(AnalysisJob.asset_id == asset_id)
    if status:
        q = q.filter(AnalysisJob.status == status)
    items = q.order_by(AnalysisJob.created_at.desc()).all()
    return {"data": [_serialize_job(j) for j in items], "total": len(items)}


@router.get("/{analysis_id}")
def get_analysis(
    analysis_id: str,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    job = db.query(AnalysisJob).filter(AnalysisJob.id == analysis_id, AnalysisJob.org_id == ctx.org_id).first()
    if not job:
        raise OriginXError(404, "analysis_not_found", "Analysis job not found.")
    return {"data": _serialize_job(job)}


@router.get("/{analysis_id}/status")
def get_analysis_status(
    analysis_id: str,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    job = db.query(AnalysisJob).filter(AnalysisJob.id == analysis_id, AnalysisJob.org_id == ctx.org_id).first()
    if not job:
        raise OriginXError(404, "analysis_not_found", "Analysis job not found.")
    return {
        "data": {
            "id": job.id,
            "status": job.status,
            "progress": job.progress,
            "decision": job.decision,
            "error_message": job.error_message,
        }
    }


@router.get("/{analysis_id}/results")
def get_analysis_results(
    analysis_id: str,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    job = db.query(AnalysisJob).filter(AnalysisJob.id == analysis_id, AnalysisJob.org_id == ctx.org_id).first()
    if not job:
        raise OriginXError(404, "analysis_not_found", "Analysis job not found.")
    findings = (
        db.query(ModuleFinding)
        .filter(ModuleFinding.analysis_id == job.id, ModuleFinding.org_id == ctx.org_id)
        .all()
    )
    data = _serialize_job(job)
    data["findings"] = [_serialize_finding(f) for f in findings]
    return {"data": data}


@router.post("/{analysis_id}/cancel")
def cancel_analysis(
    analysis_id: str,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    job = db.query(AnalysisJob).filter(AnalysisJob.id == analysis_id, AnalysisJob.org_id == ctx.org_id).first()
    if not job:
        raise OriginXError(404, "analysis_not_found", "Analysis job not found.")
    if job.status in {"completed", "failed"}:
        raise OriginXError(400, "cannot_cancel", f"Cannot cancel analysis in status '{job.status}'.")
    job.status = "cancelled"
    db.commit()
    return {"data": _serialize_job(job)}
