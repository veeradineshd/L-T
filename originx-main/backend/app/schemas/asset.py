import uuid
from datetime import datetime
from typing import Generic, TypeVar
from pydantic import BaseModel, ConfigDict

T = TypeVar("T")


class Envelope(BaseModel, Generic[T]):
    success: bool = True
    data: T
    meta: dict | None = None


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    created_at: datetime


class AssetOut(ORM):
    filename: str
    mime: str
    kind: str
    size: int
    sha256: str
    meta: dict
    parent_asset_id: uuid.UUID | None
