from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.core.dependencies import VALID_ROLES, CurrentContext, require_roles
from app.core.exceptions import OriginXError
from app.core.security import hash_password
from app.database.connection import get_db
from app.database.models import OrganizationMembership, User
from app.services.audit_service import record_audit

router = APIRouter(prefix="/users", tags=["users"])


class UserCreateRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=200)
    password: str = Field(default="ChangeMe123!", min_length=8)
    role: str = "analyst"


class UserUpdateRequest(BaseModel):
    role: Optional[str] = None
    full_name: Optional[str] = None
    is_active: Optional[bool] = None


@router.get("")
def list_users(
    ctx: CurrentContext = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(OrganizationMembership, User)
        .join(User, User.id == OrganizationMembership.user_id)
        .filter(OrganizationMembership.org_id == ctx.org_id)
        .all()
    )
    return {
        "data": [
            {
                "id": u.id,
                "email": u.email,
                "full_name": u.full_name,
                "role": m.role,
                "is_active": u.is_active,
                "created_at": u.created_at.isoformat(),
            }
            for m, u in rows
        ]
    }


@router.post("")
def add_user(
    body: UserCreateRequest,
    ctx: CurrentContext = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    role = body.role.lower()
    if role not in VALID_ROLES:
        raise OriginXError(400, "invalid_role", f"Role must be one of {sorted(VALID_ROLES)}")

    user = db.query(User).filter(User.email == body.email.lower()).first()
    if not user:
        user = User(
            email=body.email.lower(),
            full_name=body.full_name.strip(),
            password_hash=hash_password(body.password),
            is_active=True,
        )
        db.add(user)
        db.flush()

    existing = (
        db.query(OrganizationMembership)
        .filter(OrganizationMembership.user_id == user.id, OrganizationMembership.org_id == ctx.org_id)
        .first()
    )
    if existing:
        raise OriginXError(409, "member_exists", "User is already a member of this organization.")

    db.add(OrganizationMembership(user_id=user.id, org_id=ctx.org_id, role=role))
    record_audit(
        db,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="user.add",
        resource_type="user",
        resource_id=user.id,
        details={"email": user.email, "role": role},
    )
    db.commit()
    return {
        "data": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": role,
            "is_active": user.is_active,
        }
    }


@router.put("/{user_id}")
def update_user(
    user_id: str,
    body: UserUpdateRequest,
    ctx: CurrentContext = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    membership = (
        db.query(OrganizationMembership)
        .filter(OrganizationMembership.user_id == user_id, OrganizationMembership.org_id == ctx.org_id)
        .first()
    )
    if not membership:
        raise OriginXError(404, "user_not_found", "User not found in this organization.")
    user = db.query(User).filter(User.id == user_id).first()
    if body.role is not None:
        role = body.role.lower()
        if role not in VALID_ROLES:
            raise OriginXError(400, "invalid_role", f"Role must be one of {sorted(VALID_ROLES)}")
        membership.role = role
    if body.full_name is not None and user:
        user.full_name = body.full_name.strip()
    if body.is_active is not None and user:
        user.is_active = body.is_active
    record_audit(
        db,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="user.update",
        resource_type="user",
        resource_id=user_id,
        details={"role": membership.role},
    )
    db.commit()
    return {
        "data": {
            "id": user_id,
            "email": user.email if user else "",
            "full_name": user.full_name if user else "",
            "role": membership.role,
            "is_active": user.is_active if user else False,
        }
    }


@router.delete("/{user_id}")
def remove_user(
    user_id: str,
    ctx: CurrentContext = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    membership = (
        db.query(OrganizationMembership)
        .filter(OrganizationMembership.user_id == user_id, OrganizationMembership.org_id == ctx.org_id)
        .first()
    )
    if not membership:
        raise OriginXError(404, "user_not_found", "User not found in this organization.")
    db.delete(membership)
    record_audit(
        db,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="user.remove",
        resource_type="user",
        resource_id=user_id,
    )
    db.commit()
    return {"data": {"deleted": True, "id": user_id}}
