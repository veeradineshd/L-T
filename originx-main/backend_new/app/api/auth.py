from __future__ import annotations

import re
from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.core.dependencies import CurrentContext, get_current_context
from app.core.exceptions import OriginXError
from app.core.security import create_token, decode_token, hash_password, verify_password
from app.database.connection import get_db
from app.database.models import Organization, OrganizationMembership, RevokedToken, User
from app.services.audit_service import record_audit
from app.services.policy_service import ensure_default_policies

router = APIRouter(prefix="/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=200)
    organization_name: Optional[str] = Field(default=None, max_length=200)
    org_name: Optional[str] = Field(default=None, max_length=200)
    region: str = "india"


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class RecoverRequest(BaseModel):
    email: EmailStr


def _slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return s[:80] or "org"


def _session_payload(user: User, org: Organization, role: str) -> dict:
    access = create_token(user.id, "access", {"org_id": org.id, "role": role, "email": user.email})
    refresh = create_token(user.id, "refresh", {"org_id": org.id, "role": role})
    return {
        "access_token": access,
        "refresh_token": refresh,
        "token_type": "bearer",
        "org_id": org.id,
        "org_name": org.name,
        "role": role,
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": role,
            "org_id": org.id,
            "org_name": org.name,
        },
    }


@router.post("/register")
def register(body: RegisterRequest, db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.email == body.email.lower()).first()
    if existing:
        raise OriginXError(409, "email_exists", "An account with this email already exists.")

    org_label = body.organization_name or body.org_name or f"{body.full_name}'s Organization"
    base_slug = _slugify(org_label)
    slug = base_slug
    i = 1
    while db.query(Organization).filter(Organization.slug == slug).first():
        i += 1
        slug = f"{base_slug}-{i}"

    org = Organization(name=org_label, slug=slug, region=body.region or "india")
    db.add(org)
    db.flush()

    user = User(
        email=body.email.lower(),
        full_name=body.full_name.strip(),
        password_hash=hash_password(body.password),
        is_active=True,
    )
    db.add(user)
    db.flush()

    membership = OrganizationMembership(user_id=user.id, org_id=org.id, role="admin")
    db.add(membership)
    ensure_default_policies(db, org.id)
    record_audit(
        db,
        org_id=org.id,
        actor_id=user.id,
        action="auth.register",
        resource_type="user",
        resource_id=user.id,
        details={"email": user.email, "role": "admin"},
    )
    db.commit()
    return {"data": _session_payload(user, org, "admin")}


@router.post("/login")
def login(body: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == body.email.lower(), User.is_active.is_(True)).first()
    if not user or not verify_password(body.password, user.password_hash):
        raise OriginXError(401, "invalid_credentials", "Invalid email or password.")

    membership = (
        db.query(OrganizationMembership)
        .filter(OrganizationMembership.user_id == user.id)
        .first()
    )
    if not membership:
        raise OriginXError(403, "no_organization", "User has no organization membership.")

    org = db.query(Organization).filter(Organization.id == membership.org_id).first()
    if not org:
        raise OriginXError(403, "no_organization", "Organization not found.")

    ensure_default_policies(db, org.id)
    record_audit(
        db,
        org_id=org.id,
        actor_id=user.id,
        action="auth.login",
        resource_type="user",
        resource_id=user.id,
    )
    db.commit()
    return {"data": _session_payload(user, org, membership.role)}


@router.post("/refresh")
def refresh(body: RefreshRequest, db: Session = Depends(get_db)):
    payload = decode_token(body.refresh_token)
    if not payload or payload.get("type") != "refresh":
        raise OriginXError(401, "invalid_refresh_token", "Invalid or expired refresh token.")

    jti = payload.get("jti")
    if jti and db.query(RevokedToken).filter(RevokedToken.jti == jti).first():
        raise OriginXError(401, "token_revoked", "Refresh token has been revoked.")

    user = db.query(User).filter(User.id == payload.get("sub"), User.is_active.is_(True)).first()
    if not user:
        raise OriginXError(401, "user_not_found", "User not found.")

    membership = (
        db.query(OrganizationMembership)
        .filter(
            OrganizationMembership.user_id == user.id,
            OrganizationMembership.org_id == payload.get("org_id"),
        )
        .first()
    )
    if not membership:
        raise OriginXError(403, "org_access_denied", "Organization access denied.")

    org = db.query(Organization).filter(Organization.id == membership.org_id).first()
    if not org:
        raise OriginXError(403, "org_access_denied", "Organization not found.")

    return {"data": _session_payload(user, org, membership.role)}


@router.post("/logout")
def logout(ctx: CurrentContext = Depends(get_current_context), db: Session = Depends(get_db)):
    if ctx.token_jti:
        db.add(RevokedToken(jti=ctx.token_jti))
    record_audit(
        db,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="auth.logout",
        resource_type="user",
        resource_id=ctx.user.id,
    )
    db.commit()
    return {"data": {"logged_out": True}}


@router.post("/recover")
def recover(body: RecoverRequest):
    return {
        "data": {
            "sent": True,
            "message": "If an account exists for that email, recovery instructions have been queued.",
        }
    }


@router.get("/me")
def me(ctx: CurrentContext = Depends(get_current_context), db: Session = Depends(get_db)):
    org = db.query(Organization).filter(Organization.id == ctx.org_id).first()
    return {
        "data": {
            "id": ctx.user.id,
            "email": ctx.user.email,
            "full_name": ctx.user.full_name,
            "role": ctx.role,
            "org_id": ctx.org_id,
            "org_name": org.name if org else "",
        }
    }
