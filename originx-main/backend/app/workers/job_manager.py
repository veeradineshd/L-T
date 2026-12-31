import threading
from sqlalchemy import select
from app.core.config import get_settings
from app.database.connection import new_session
from app.database.models import Job
from app.services.analysis_service import run_job


def dispatch(job_id) -> None:
    """Worker mode: the queued row is the queue. Inline mode (development): run in a thread."""
    if get_settings().job_mode == "inline":
        threading.Thread(target=run_job, args=(job_id,), daemon=True).start()


def next_job():
    db = new_session()
    try:
        return db.scalar(select(Job.id).where(Job.status == "queued").order_by(Job.created_at).limit(1))
    finally:
        db.close()
