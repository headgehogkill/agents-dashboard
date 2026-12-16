from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


RunStatus = Literal["queued", "running", "completed", "failed", "cancelled"]
DigestKind = Literal["morning", "evening"]


class DigestParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: DigestKind = "morning"


class RunCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent_id: Literal["personal-assistant"] = "personal-assistant"
    action: Literal["digest"] = "digest"
    params: DigestParams = Field(default_factory=DigestParams)


class ArtifactOut(BaseModel):
    id: str
    run_id: str
    kind: str
    name: str
    mime_type: str
    size_bytes: int
    created_at: str
    content_url: str
    download_url: str


class RunOut(BaseModel):
    id: str
    agent_id: str
    action: str
    status: RunStatus
    params: dict[str, Any]
    result: dict[str, Any]
    summary: str
    error: str | None
    log_output: str
    exit_code: int | None
    created_at: str
    started_at: str | None
    finished_at: str | None
    artifacts: list[ArtifactOut]


class AgentActionOut(BaseModel):
    id: str
    title: str
    description: str
    params: dict[str, Any]


class AgentOut(BaseModel):
    id: str
    name: str
    description: str
    version: str
    available: bool
    actions: list[AgentActionOut]


class HealthOut(BaseModel):
    status: str
    version: str
    agent_script_available: bool
