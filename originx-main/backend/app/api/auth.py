import uuid
from fastapi import APIRouter, Depends
from sqlalchemy import select
from app.core.config import get_settings
from app.core.dependencies import claims, get_db
from app.core.exceptions import AppError, Conflict, Unauthorized, Unavailable
from app.database.connection import new_session
from app.database.models import Member, Organisation, Profile
from app.schemas.auth import Login, Recover, Refresh, Register
from app.services.storage_service import supabase_admin

router = APIRouter(prefix="/auth", tags=["auth"])


def anon():
    """A fresh client per request so user sessions are never shared."""
    s = get_settings()
    if not (s.supabase_url and s.supabase_anon_key):
        raise Unavailable("Supabase is not configured")
    from supabase import create_client
    return create_client(s.supabase_url, s.supabase_anon_key)


def tokens(session):
    return None if session is None else {"access_token": session.access_token, "token_type": "bearer",
                                         "refresh_token": session.refresh_token, "expires_in": session.expires_in}


@router.post("/register", status_code=201)
def register(body: Register):
    client = anon()
    try:
        res = client.auth.sign_up({"email": body.email, "password": body.password})
    except Exception as exc:
        raise AppError("Registration was rejected") from exc
    if res.user is None or not res.user.identities:
        raise Conflict("Registration could not be completed for this email")
    db = new_session()
    try:
        user_id = uuid.UUID(res.user.id)
        db.add(Profile(id=user_id, email=body.email.lower(), full_name=body.full_name))
        org = Organisation(name=body.organisation_name)
        db.add(org)
        db.flush()
        db.add(Member(organisation_id=org.id, user_id=user_id, role="administrator"))
        db.commit()
        return {"success": True, "data": {"user_id": str(user_id), "organisation_id": str(org.id),
                                          "session": tokens(res.session)}}
    finally:
        db.close()


@router.post("/login")
def login(body: Login):
    client = anon()
    try:
        res = client.auth.sign_in_with_password({"email": body.email, "password": body.password})
    except Exception as exc:
        raise Unauthorized("Invalid email or password") from exc
    return {"success": True, "data": tokens(res.session)}


@router.post("/refresh")
def refresh(body: Refresh):
    client = anon()
    try:
        res = client.auth.refresh_session(body.refresh_token)
    except Exception as exc:
        raise Unauthorized("Refresh token is not valid") from exc
    return {"success": True, "data": tokens(res.session)}


@router.post("/logout")
def logout(c: dict = Depends(claims)):
    """Revokes refresh tokens. The current access token stays valid until it expires."""
    try:
        supabase_admin().auth.admin.sign_out(c["_token"])
    except Exception as exc:
        raise Unavailable("Logout could not be completed") from exc
    return {"success": True, "data": {"logged_out": True}}


@router.post("/recover")
def recover(body: Recover):
    client = anon()
    try:
        client.auth.reset_password_for_email(body.email, {"redirect_to": get_settings().password_reset_redirect})
    except Exception:
        pass  # never reveal whether an account exists
    return {"success": True, "data": {"message": "If the account exists, a recovery email has been sent"}}


@router.get("/me")
def me(c: dict = Depends(claims), db=Depends(get_db)):
    user_id = uuid.UUID(c["sub"])
    profile = db.get(Profile, user_id)
    memberships = db.scalars(select(Member).where(Member.user_id == user_id)).all()
    return {"success": True, "data": {
        "user_id": str(user_id), "email": c.get("email"), "full_name": profile.full_name if profile else "",
        "memberships": [{"organisation_id": str(m.organisation_id), "role": m.role} for m in memberships]}}
