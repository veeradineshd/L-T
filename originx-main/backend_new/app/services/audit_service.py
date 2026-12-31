from __future__ import annotations

from typing import Any, Optional

from sqlalchemy.orm import Session

from app.database.models import AuditLog


def record_audit(
    db: Session,
    *,
    org_id: str,
    actor_id: Optional[str],
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    details: Optional[dict[str, Any]] = None,
) -> AuditLog:
    entry = AuditLog(
        org_id=org_id,
        actor_id=actor_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details=details or {},
    )
    db.add(entry)
    db.flush()
    return entry
