from typing import Literal
from pydantic import BaseModel, EmailStr, Field

Role = Literal["administrator", "analyst", "reviewer", "publisher"]


class Register(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    full_name: str = Field("", max_length=120)
    organisation_name: str = Field(min_length=2, max_length=120)


class Login(BaseModel):
    email: EmailStr
    password: str


class Refresh(BaseModel):
    refresh_token: str


class Recover(BaseModel):
    email: EmailStr


class MemberAdd(BaseModel):
    email: EmailStr
    role: Role


class RoleChange(BaseModel):
    role: Role
