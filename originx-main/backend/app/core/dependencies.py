import uuid
from dataclasses import dataclass
from fastapi import Depends, Header, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.exceptions import Forbidden, Unauthorized
from app.core.security import verify_token
from app.database.connection import new_session
from app.database.models import Member
from app.database.repositories import Repo

bearer = HTTPBearer(auto_error=False)
ADMIN, ANALYST, REVIEWER, PUBLISHER = "administrator", "analyst", "reviewer", "publisher"


def claims(cred: HTTPAuthorizationCredentials | None = Depends(bearer)) -> dict:
    if cred is None:
        raise Unauthorized("Missing bearer token")
    return {**verify_token(cred.credentials), "_token": cred.credentials}


def get_db(c: dict = Depends(claims)):
    db = new_session()
    db.info["claims"] = {k: v for k, v in c.items() if k != "_token"}
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@dataclass
class Context:
    user_id: uuid.UUID
    org_id: uuid.UUID
    role: str
    db: Session

    @property
    def repo(self) -> Repo:
        return Repo(self.db, self.org_id)


def context(c: dict = Depends(claims), db: Session = Depends(get_db),
            x_organisation_id: uuid.UUID | None = Header(None)) -> Context:
    q = select(Member).where(Member.user_id == uuid.UUID(c["sub"]))
    if x_organisation_id:
        q = q.where(Member.organisation_id == x_organisation_id)
    member = db.scalars(q.order_by(Member.created_at)).first()
    if member is None:
        raise Forbidden("You are not a member of this organisation")
    return Context(member.user_id, member.organisation_id, member.role, db)


def require(*roles: str):
    def check(ctx: Context = Depends(context)) -> Context:
        if ctx.role != ADMIN and ctx.role not in roles:
            raise Forbidden("Your role does not permit this action")
        return ctx
    return check


class Paging:
    def __init__(self, page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)):
        self.page, self.page_size = page, page_size
