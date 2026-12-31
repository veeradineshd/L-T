from dataclasses import dataclass, field
from pydantic import BaseModel, ConfigDict, Field, field_validator

# completed: every attempted capability ran.
# partial: some capabilities ran, at least one expected capability did not.
# unavailable: nothing that matters could run (model, dependency or service missing).
# failed: execution raised an error.
# not_applicable: the capability does not apply to this media type.
# demo: demonstration-only output; never a forensic result.
STATUSES = ("completed", "partial", "unavailable", "failed", "not_applicable", "demo")


class Finding(BaseModel):
    code: str
    message: str
    severity: str = "info"  # info | review | high
    data: dict = Field(default_factory=dict)


class ModuleOutput(BaseModel):
    model_config = ConfigDict(protected_namespaces=(), validate_assignment=True)
    module: str
    status: str = "completed"
    findings: list[Finding] = Field(default_factory=list)
    scores: dict = Field(default_factory=dict)
    limitations: list[str] = Field(default_factory=list)
    model_version: str = "rules-1.0"
    model_name: str | None = None
    artifacts: list[dict] = Field(default_factory=list)
    capabilities_attempted: list[str] = Field(default_factory=list)
    capabilities_completed: list[str] = Field(default_factory=list)
    capabilities_unavailable: list[str] = Field(default_factory=list)
    coverage: float | None = None  # completed / attempted; None when nothing was attempted

    @field_validator("status")
    @classmethod
    def known_status(cls, value: str) -> str:
        # An unrecognised status can never count as a pass; the module is treated as failed upstream.
        if value not in STATUSES:
            raise ValueError(f"unknown module status: {value!r}")
        return value

    def settle(self) -> "ModuleOutput":
        """Derive coverage and status from capability bookkeeping.

        Every capability that was completed, unavailable or attempted is part of the expected set, so a
        capability can never drop out of the coverage denominator. A module that claims completion while
        any expected capability is unavailable is downgraded: to partial when something completed,
        otherwise to unavailable. failed, demo and not_applicable are set explicitly and never overridden.
        """
        if self.status in ("failed", "demo", "not_applicable"):
            return self
        expected = set(self.capabilities_attempted) | set(self.capabilities_completed) | set(
            self.capabilities_unavailable)
        done = set(self.capabilities_completed) & expected
        self.capabilities_attempted = sorted(expected)
        self.capabilities_completed = sorted(done)
        self.capabilities_unavailable = sorted(set(self.capabilities_unavailable) & expected - done)
        self.coverage = round(len(done) / len(expected), 4) if expected else None
        if self.capabilities_unavailable:
            self.status = "partial" if done else "unavailable"
        elif expected and done != expected:
            self.status = "partial" if done else "unavailable"
        return self

    def record(self, name: str, completed: bool, limitation: str | None = None) -> None:
        """Register one capability outcome. Use this instead of editing the lists directly."""
        if name not in self.capabilities_attempted:
            self.capabilities_attempted.append(name)
        if completed:
            if name not in self.capabilities_completed:
                self.capabilities_completed.append(name)
        elif name not in self.capabilities_unavailable:
            self.capabilities_unavailable.append(name)
        if limitation and limitation not in self.limitations:
            self.limitations.append(limitation)


@dataclass
class ModuleInput:
    path: str
    kind: str
    filename: str
    sha256: str
    meta: dict = field(default_factory=dict)
    declared: dict = field(default_factory=dict)  # uploader declarations: identities, usage, ai_disclosed
    references: list[dict] = field(default_factory=list)  # organisation rights vault fingerprints
    consents: list[dict] = field(default_factory=list)
    previous: dict = field(default_factory=dict)  # earlier module outputs
    policy: dict = field(default_factory=dict)  # merged policy config
    region: str = "india"
    save_artifact: object = None  # callable(name, bytes, mime) -> storage key
