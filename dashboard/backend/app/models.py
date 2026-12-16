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


class CalendarEventOut(BaseModel):
    uid: str
    calendar: str
    summary: str
    date: str
    start: str | None
    end: str | None
    end_date: str
    all_day: bool
    location: str
    description: str
    repeated: bool
    attendees_count: int


class CalendarSourceOut(BaseModel):
    calendar: int
    name: str
    type: str
    status: Literal["ok", "error"]
    events_count: int
    error: str | None = None


class CalendarActivitiesOut(BaseModel):
    status: Literal["ok", "partial", "error", "not_configured"]
    calendars: list[CalendarSourceOut]
    events: list[CalendarEventOut]


class TodoTaskOut(BaseModel):
    id: str
    content: str
    description: str
    project: str
    priority: str
    labels: list[str]
    due: str
    due_time: str | None
    url: str


class TodoistActivitiesOut(BaseModel):
    status: Literal["ok", "error", "not_configured"]
    tasks_count: int
    tasks: list[TodoTaskOut]
    error: str | None = None


class JiraSummaryOut(BaseModel):
    status: Literal["ok", "error", "not_configured"]
    project_name: str = ""
    project_key: str = ""
    total: int = 0
    done: int = 0
    open: int = 0
    url: str = ""
    error: str | None = None


class ActivitiesOut(BaseModel):
    date: str
    timezone: str
    generated_at: str
    calendar: CalendarActivitiesOut
    todoist: TodoistActivitiesOut
    jira: JiraSummaryOut
