"""Audit events. Live progress reaches clients through Supabase Realtime on analysis_jobs."""
from app.database.models import AuditLog
from app.database.repositories import Repo
from app.utils.hashing import sha256_json


def record(repo: Repo, actor, action: str, target_type: str, target_id, details: dict | None = None):
    details = details or {}
    repo.add(AuditLog, actor_id=actor, action=action, target_type=target_type, target_id=str(target_id),
             details=details, entry_hash=sha256_json([str(repo.org_id), str(actor), action, target_type,
                                                      str(target_id), details]))
