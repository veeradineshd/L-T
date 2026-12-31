import uuid
from datetime import datetime, timezone
from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

Json = JSON().with_variant(JSONB(), "postgresql")


def now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class Org:
    organisation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)


def fk(target: str, **kw):
    return mapped_column(ForeignKey(target, ondelete="CASCADE"), index=True, **kw)


def text(**kw):
    return mapped_column(Text, **kw)


class Profile(Base):
    __tablename__ = "profiles"
    email: Mapped[str] = text(unique=True)
    full_name: Mapped[str] = text(default="")


class Organisation(Base):
    __tablename__ = "organisations"
    name: Mapped[str] = text()


class Member(Org, Base):
    __tablename__ = "organisation_members"
    user_id: Mapped[uuid.UUID] = fk("profiles.id")
    role: Mapped[str] = mapped_column(String(20))  # administrator|analyst|reviewer|publisher
    __table_args__ = (UniqueConstraint("organisation_id", "user_id"),)


class Asset(Org, Base):
    __tablename__ = "assets"
    uploaded_by: Mapped[uuid.UUID] = fk("profiles.id")
    filename: Mapped[str] = text()
    storage_path: Mapped[str] = text()
    mime: Mapped[str] = mapped_column(String(100))
    kind: Mapped[str] = mapped_column(String(10))
    size: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    meta: Mapped[dict] = mapped_column(Json, default=dict)
    parent_asset_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("assets.id"), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (Index("ix_assets_org_sha", "organisation_id", "sha256"),)


class Job(Org, Base):
    __tablename__ = "analysis_jobs"
    asset_id: Mapped[uuid.UUID] = fk("assets.id")
    requested_by: Mapped[uuid.UUID] = fk("profiles.id")
    status: Mapped[str] = mapped_column(String(12), default="queued", index=True)
    progress: Mapped[int] = mapped_column(Integer, default=0)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    region: Mapped[str] = mapped_column(String(12), default="india")
    context: Mapped[dict] = mapped_column(Json, default=dict)
    idempotency_key: Mapped[str | None] = mapped_column(String(100), nullable=True)
    error: Mapped[str | None] = text(nullable=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (UniqueConstraint("organisation_id", "idempotency_key"),)


class ModuleResult(Org, Base):
    __tablename__ = "module_results"
    job_id: Mapped[uuid.UUID] = fk("analysis_jobs.id")
    module: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20))
    output: Mapped[dict] = mapped_column(Json, default=dict)
    __table_args__ = (UniqueConstraint("job_id", "module"),)


class Node(Org, Base):
    __tablename__ = "provenance_nodes"
    node_type: Mapped[str] = mapped_column(String(30))
    ref_key: Mapped[str] = text()
    label: Mapped[str] = text()
    data: Mapped[dict] = mapped_column(Json, default=dict)
    __table_args__ = (UniqueConstraint("organisation_id", "node_type", "ref_key"),)


class Edge(Org, Base):
    __tablename__ = "provenance_edges"
    source_id: Mapped[uuid.UUID] = fk("provenance_nodes.id")
    target_id: Mapped[uuid.UUID] = fk("provenance_nodes.id")
    relation: Mapped[str] = mapped_column(String(30))
    job_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("analysis_jobs.id"), nullable=True)
    __table_args__ = (UniqueConstraint("organisation_id", "source_id", "target_id", "relation"),)


class RightsAsset(Org, Base):
    __tablename__ = "rights_assets"
    title: Mapped[str] = text()
    owner: Mapped[str] = text()
    licence_status: Mapped[str] = mapped_column(String(30), default="all_rights_reserved")
    storage_path: Mapped[str | None] = text(nullable=True)
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    fingerprint: Mapped[dict] = mapped_column(Json, default=dict)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Consent(Org, Base):
    __tablename__ = "consent_records"
    person_name: Mapped[str] = text()
    consent_type: Mapped[str] = mapped_column(String(10))  # face|voice
    scope: Mapped[list] = mapped_column(Json, default=list)
    valid_from: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    valid_until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str] = text(default="")


class Policy(Org, Base):
    __tablename__ = "policy_definitions"
    name: Mapped[str] = text()
    region: Mapped[str] = mapped_column(String(12))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class PolicyVersion(Org, Base):
    __tablename__ = "policy_versions"
    policy_id: Mapped[uuid.UUID] = fk("policy_definitions.id")
    version: Mapped[int] = mapped_column(Integer)
    config: Mapped[dict] = mapped_column(Json)
    checksum: Mapped[str] = mapped_column(String(64))
    created_by: Mapped[uuid.UUID] = fk("profiles.id")
    __table_args__ = (UniqueConstraint("policy_id", "version"),)


class Decision(Org, Base):
    __tablename__ = "compliance_decisions"
    job_id: Mapped[uuid.UUID] = fk("analysis_jobs.id")
    asset_id: Mapped[uuid.UUID] = fk("assets.id")
    verdict: Mapped[str] = mapped_column(String(5))
    risk_level: Mapped[str] = mapped_column(String(10))
    details: Mapped[dict] = mapped_column(Json)


class Evidence(Org, Base):
    __tablename__ = "evidence_records"
    job_id: Mapped[uuid.UUID] = fk("analysis_jobs.id", unique=True)
    bundle: Mapped[dict] = mapped_column(Json)
    digest: Mapped[str] = mapped_column(String(64))
    signature: Mapped[str] = text()
    public_key: Mapped[str] = text()


class AuditLog(Org, Base):
    __tablename__ = "audit_logs"
    actor_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    action: Mapped[str] = mapped_column(String(60))
    target_type: Mapped[str] = mapped_column(String(30))
    target_id: Mapped[str] = text()
    details: Mapped[dict] = mapped_column(Json, default=dict)
    entry_hash: Mapped[str] = mapped_column(String(64))


class Review(Org, Base):
    __tablename__ = "review_records"
    decision_id: Mapped[uuid.UUID] = fk("compliance_decisions.id")
    reviewer_id: Mapped[uuid.UUID] = fk("profiles.id")
    outcome: Mapped[str] = mapped_column(String(20))
    comments: Mapped[str] = text()


class Integration(Org, Base):
    __tablename__ = "integration_configs"
    name: Mapped[str] = text()
    kind: Mapped[str] = mapped_column(String(30))
    config: Mapped[dict] = mapped_column(Json, default=dict)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
