"""A2A (Agent2Agent Protocol) AgentCard and Task schemas."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.migration import MigrationCreateRequest


class AgentSkill(BaseModel):
    """Single discoverable skill advertised on /.well-known/agent-card.json."""

    id: str
    name: str
    description: str
    tags: list[str] = Field(default_factory=list)
    input_modes: list[str] = Field(default_factory=lambda: ["application/json"])
    output_modes: list[str] = Field(default_factory=lambda: ["application/json", "text/event-stream"])


class AgentCapabilities(BaseModel):
    """Protocol capabilities supported by MigrateForge A2A endpoint."""

    streaming: bool = True
    push_notifications: bool = False
    state_transition_history: bool = True
    hitl_interrupts: bool = True


class AgentCard(BaseModel):
    """A2A AgentCard published at GET /.well-known/agent-card.json."""

    name: str = "MigrateForge"
    description: str = (
        "Autonomous Multi-Track Codebase Migration Studio supporting dependency-ordered "
        "Python in-place upgrades, Vanilla HTML/CSS/JS & jQuery -> React/Next.js modernizations, "
        "and custom migrations with per-wave HITL verification."
    )
    url: str = "http://localhost:8000"
    version: str = "0.1.0"
    protocol_version: str = "0.2"
    capabilities: AgentCapabilities = Field(default_factory=AgentCapabilities)
    skills: list[AgentSkill] = Field(default_factory=list)
    authentication: dict[str, Any] = Field(
        default_factory=lambda: {
            "schemes": ["persona-hmac-headers"],
            "headers": [
                "X-MigrateForge-Tenant",
                "X-MigrateForge-Clearance",
                "X-MigrateForge-Signature",
            ],
        }
    )


A2ATaskState = Literal["submitted", "working", "input-required", "completed", "canceled", "failed"]


class A2ATaskCreateRequest(BaseModel):
    """Request payload for POST /api/a2a/tasks."""

    task_id: str | None = None
    skill_id: str = "run-wave-migration"
    migration: MigrationCreateRequest
    metadata: dict[str, Any] = Field(default_factory=dict)


class A2ATaskStatus(BaseModel):
    """Current lifecycle status of an A2A task."""

    state: A2ATaskState
    message: str | None = None
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class A2ATaskResponse(BaseModel):
    """Response payload for POST /api/a2a/tasks and GET /api/a2a/tasks/{task_id}."""

    task_id: str
    skill_id: str
    migration_id: str
    status: A2ATaskStatus
    artifacts: list[dict[str, Any]] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
