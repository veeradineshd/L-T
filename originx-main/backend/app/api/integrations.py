import uuid
from typing import Literal
from fastapi import APIRouter, Depends
from pydantic import BaseModel, field_validator
from app.core.dependencies import Context, require
from app.database.models import Integration
from app.services.notification_service import record

router = APIRouter(prefix="/integrations", tags=["integrations"])
admin = require()


class IntegrationIn(BaseModel):
    name: str
    kind: Literal["webhook", "cms", "social"]
    config: dict = {}
    enabled: bool = True

    @field_validator("config")
    @classmethod
    def no_secrets(cls, value):
        if any(word in str(value).lower() for word in ("secret", "password", "token", "api_key", "apikey")):
            raise ValueError("Do not store credentials here; use environment variables")
        return value


def out(i: Integration) -> dict:
    return {"id": str(i.id), "name": i.name, "kind": i.kind, "config": i.config, "enabled": i.enabled}


@router.get("")
def list_integrations(ctx: Context = Depends(admin)):
    return {"success": True, "data": [out(i) for i in ctx.repo.all(Integration)]}


@router.post("", status_code=201)
def create(body: IntegrationIn, ctx: Context = Depends(admin)):
    """Stores configuration only. No outbound delivery is implemented yet."""
    item = ctx.repo.add(Integration, **body.model_dump())
    record(ctx.repo, ctx.user_id, "integration.created", "integration", item.id)
    return {"success": True, "data": out(item)}


@router.delete("/{integration_id}")
def delete(integration_id: uuid.UUID, ctx: Context = Depends(admin)):
    ctx.db.delete(ctx.repo.get(Integration, integration_id))
    record(ctx.repo, ctx.user_id, "integration.deleted", "integration", integration_id)
    return {"success": True, "data": {"deleted": True}}
