from datetime import datetime
from typing import Literal
from pydantic import AwareDatetime, BaseModel, Field, model_validator


class ConsentIn(BaseModel):
    person_name: str = Field(min_length=1, max_length=200)
    consent_type: Literal["face", "voice"]
    scope: list[str] = Field(default_factory=list, description="Permitted uses; empty means unrestricted")
    valid_from: AwareDatetime
    valid_until: AwareDatetime
    notes: str = ""

    @model_validator(mode="after")
    def order(self):
        if self.valid_until <= self.valid_from:
            raise ValueError("valid_until must be after valid_from")
        return self


class ConsentOut(BaseModel):
    id: str
    person_name: str
    consent_type: str
    scope: list[str]
    valid_from: datetime
    valid_until: datetime
    revoked_at: datetime | None
    notes: str
    status: str
