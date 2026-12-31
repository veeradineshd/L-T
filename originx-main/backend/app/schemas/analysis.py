import uuid
from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
from app.schemas.asset import ORM

Region = Literal["india", "eu", "us", "organisation"]


class Declarations(BaseModel):
    creator: str | None = Field(None, max_length=200)
    ai_tool: str | None = Field(None, max_length=100)
    ai_disclosed: bool = False
    usage: str | None = Field(None, max_length=60, description="Intended use, checked against consent scope")
    consent_ids: list[str] = Field(default_factory=list, description="Consent records for people in the media")


class AnalysisCreate(BaseModel):
    asset_id: uuid.UUID
    region: Region = "india"
    declared: Declarations = Field(default_factory=Declarations)


class JobOut(ORM):
    asset_id: uuid.UUID
    status: str
    progress: int
    attempts: int
    region: str
    error: str | None
    finished_at: datetime | None


class ReviewCreate(BaseModel):
    analysis_id: uuid.UUID
    outcome: Literal["approve", "reject", "request_changes"]
    comments: str = Field(min_length=3, max_length=2000)


# ---- Typed analysis results (V4). extra="allow" keeps every field the V3 frontend already reads. ----

ModuleStatus = Literal["completed", "partial", "unavailable", "failed", "not_applicable", "demo"]
Verdict = Literal["GO", "FLAG", "BLOCK"]
ReviewStatus = Literal["none", "approved", "rejected", "changes_requested"]


class ModuleResultOut(BaseModel):
    model_config = ConfigDict(extra="allow")
    module: str
    status: ModuleStatus
    findings: list[dict] = []
    scores: dict = {}
    limitations: list[str] = []
    model_name: str | None = None
    model_version: str = ""
    capabilities_attempted: list[str] = []
    capabilities_completed: list[str] = []
    capabilities_unavailable: list[str] = []
    coverage: float | None = None
    artifacts: list[dict] = []


class DecisionOut(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str
    verdict: Verdict                       # the automated verdict; reviews never rewrite it
    automated_verdict: Verdict | None = None
    review_status: ReviewStatus | None = None
    publication_authorized: bool | None = None
    publication_reason: str | None = None
    risk_level: str
    triggers: list[dict] = []
    policy_ids: list[str] = []
    explanations: list[str] = []
    required_actions: list[str] = []
    module_status: dict[str, str] = {}
    not_assessed: list[str] = []
    capability_gaps: dict[str, list[str]] = {}
    missing_modules: list[str] = []


class AnalysisResultsOut(BaseModel):
    model_config = ConfigDict(extra="allow")
    analysis_id: str
    status: str
    modules: dict[str, ModuleResultOut]
    decision: DecisionOut | None = None
