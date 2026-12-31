from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.exceptions import OriginXError
from app.core.security import decode_token
from app.database.connection import get_db
from app.database.models import OrganizationMembership, User

bearer_scheme = HTTPBearer(auto_error=False)

VALID_ROLES = {"admin", "analyst", "reviewer", "publisher"}


@dataclass
class CurrentContext:
    user: User
    org_id: str
    role: str
    token_jti: Optional[str] = None


def get_current_context(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    x_organisation_id: Optional[str] = Header(default=None, alias="X-Organisation-Id"),
    db: Session = Depends(get_db),
) -> CurrentContext:
    if not credentials or not credentials.credentials:
        raise OriginXError(401, "unauthorized", "Authentication required.")

    payload = decode_token(credentials.credentials)
    if not payload or payload.get("type") != "access":
        raise OriginXError(401, "invalid_token", "Invalid or expired access token.")

    user_id = payload.get("sub")
    user = db.query(User).filter(User.id == user_id, User.is_active.is_(True)).first()
    if not user:
        raise OriginXError(401, "user_not_found", "User account not found or disabled.")

    org_id = x_organisation_id or payload.get("org_id")
    if org_id:
        membership = (
            db.query(OrganizationMembership)
            .filter(
                OrganizationMembership.user_id == user.id,
                OrganizationMembership.org_id == org_id,
            )
            .first()
        )
    else:
        membership = (
            db.query(OrganizationMembership)
            .filter(OrganizationMembership.user_id == user.id)
            .first()
        )

    if not membership:
        raise OriginXError(403, "org_access_denied", "No access to the requested organization.")

    return CurrentContext(
        user=user,
        org_id=membership.org_id,
        role=membership.role,
        token_jti=payload.get("jti"),
    )


def require_roles(*allowed_roles: str) -> Callable[[CurrentContext], CurrentContext]:
    allowed = {r.lower() for r in allowed_roles}

    def checker(ctx: CurrentContext = Depends(get_current_context)) -> CurrentContext:
        if ctx.role.lower() not in allowed:
            raise OriginXError(
                403,
                "forbidden",
                f"Role '{ctx.role}' is not authorized for this action. Required: {sorted(allowed)}",
            )
        return ctx

    return checker
