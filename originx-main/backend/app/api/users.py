import uuid
from fastapi import APIRouter, Depends
from sqlalchemy import select
from app.core.dependencies import Context, context, require
from app.core.exceptions import Conflict, NotFound
from app.database.connection import new_session
from app.database.models import Member, Profile
from app.schemas.auth import MemberAdd, RoleChange
from app.services.notification_service import record

router = APIRouter(prefix="/users", tags=["users"])
admin = require()


def out(m: Member) -> dict:
    return {"id": str(m.id), "user_id": str(m.user_id), "role": m.role}


def keep_an_admin(ctx: Context, member: Member):
    if member.role == "administrator" and len(ctx.repo.all(Member, Member.role == "administrator")) == 1:
        raise Conflict("An organisation needs at least one administrator")


@router.get("")
def members(ctx: Context = Depends(context)):
    return {"success": True, "data": [out(m) for m in ctx.repo.all(Member)]}


@router.post("", status_code=201)
def add(body: MemberAdd, ctx: Context = Depends(admin)):
    lookup = new_session()
    try:
        profile = lookup.scalar(select(Profile).where(Profile.email == body.email.lower()))
    finally:
        lookup.close()
    if not profile:
        raise NotFound("No registered user has this email")
    if ctx.repo.all(Member, Member.user_id == profile.id):
        raise Conflict("User is already a member")
    member = ctx.repo.add(Member, user_id=profile.id, role=body.role)
    record(ctx.repo, ctx.user_id, "member.added", "member", member.id, {"role": body.role})
    return {"success": True, "data": out(member)}


@router.put("/{member_id}")
def change(member_id: uuid.UUID, body: RoleChange, ctx: Context = Depends(admin)):
    member = ctx.repo.get(Member, member_id)
    if body.role != "administrator":
        keep_an_admin(ctx, member)
    member.role = body.role
    record(ctx.repo, ctx.user_id, "member.role_changed", "member", member.id, {"role": body.role})
    return {"success": True, "data": out(member)}


@router.delete("/{member_id}")
def remove(member_id: uuid.UUID, ctx: Context = Depends(admin)):
    member = ctx.repo.get(Member, member_id)
    keep_an_admin(ctx, member)
    record(ctx.repo, ctx.user_id, "member.removed", "member", member.id)
    ctx.db.delete(member)
    return {"success": True, "data": {"removed": True}}
