"""AG-UI (Agent-User Interaction Protocol) SSE event contracts."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

AGUIEventType = Literal[
    "RUN_STARTED",
    "RUN_FINISHED",
    "RUN_ERROR",
    "STEP_STARTED",
    "STEP_FINISHED",
    "TOOL_CALL_START",
    "TOOL_CALL_RESULT",
    "STATE_DELTA",
    "WAVE_DAG",
    "SCREENSHOT_PAIR",
    "COST_UPDATE",
    "HITL_INTERRUPT",
]


class AGUIEvent(BaseModel):
    """Standardized AG-UI event envelope streamed over SSE."""

    type: AGUIEventType
    run_id: str
    seq: int = Field(ge=1)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    step_name: str | None = None
    wave_index: int | None = None
    tool_name: str | None = None
    message: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
