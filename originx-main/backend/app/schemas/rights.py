from typing import Literal
from pydantic import BaseModel, Field
from app.schemas.asset import ORM

Licence = Literal["all_rights_reserved", "licensed", "owned", "public_domain", "unknown"]


class RightsUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    owner: str = Field(min_length=1, max_length=200)
    licence_status: Licence


class RightsOut(ORM):
    title: str
    owner: str
    licence_status: str
    sha256: str | None
    active: bool
