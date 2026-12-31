"""Run with: python -m app.workers.analysis_worker"""
import logging
import time
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.services.analysis_service import recover_stale, run_job
from app.workers.job_manager import next_job


def main() -> None:
    configure_logging()
    get_settings().validate_production()
    log = logging.getLogger("originx.worker")
    log.info("Worker started")
    while True:
        try:
            recover_stale()
            job_id = next_job()
            if job_id:
                run_job(job_id)
                continue
        except Exception:
            log.exception("Worker loop error")
        time.sleep(2)


if __name__ == "__main__":
    main()
