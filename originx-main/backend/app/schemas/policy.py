from pydantic import BaseModel, Field
from app.schemas.analysis import Region
from app.schemas.asset import ORM


class PolicyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    region: Region
    config_yaml: str = Field(max_length=10000)
    reason: str | None = Field(None, min_length=3, max_length=500)


class PolicyEvaluate(BaseModel):
    facts: dict


class PolicyOut(ORM):
    name: str
    region: str
    active: bool
