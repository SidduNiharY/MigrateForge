"""A2A (Agent2Agent Protocol) task lifecycle routes."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.core.security import PersonaContext, get_persona_context
from app.schemas.a2a import (
    A2ATaskCreateRequest,
    A2ATaskResponse,
    A2ATaskState,
    A2ATaskStatus,
)
from app.schemas.migration import MigrationSpec, MigrationStatus

router = APIRouter(prefix="/api/a2a", tags=["a2a"])


def _map_migration_status_to_a2a(mig_status: MigrationStatus) -> A2ATaskState:
    mapping: dict[MigrationStatus, A2ATaskState] = {
        "queued": "submitted",
        "planning": "working",
        "running": "working",
        "awaiting_hitl": "input-required",
        "completed": "completed",
        "aborted": "canceled",
        "failed": "failed",
    }
    return mapping.get(mig_status, "working")


@router.post("/tasks", response_model=A2ATaskResponse, status_code=status.HTTP_201_CREATED)
async def create_a2a_task(
    payload: A2ATaskCreateRequest,
    request: Request,
    persona: PersonaContext = Depends(get_persona_context),
) -> A2ATaskResponse:
    """Create an external A2A task that triggers a MigrateForge multi-wave migration."""
    orchestrator = request.app.state.orchestrator
    task_id = payload.task_id or f"a2a-{uuid4().hex[:10]}"
    migration_id = payload.migration.migration_id or f"mig-{uuid4().hex[:10]}"

    spec = MigrationSpec(
        migration_id=migration_id,
        target=payload.migration.target,
        blueprint=payload.migration.blueprint,
        routing=payload.migration.routing,
        max_files_per_wave=payload.migration.max_files_per_wave,
        strict_typecheck=payload.migration.strict_typecheck,
    )
    run = await orchestrator.start_migration(spec=spec, persona=persona)

    task_store: dict[str, dict[str, object]] = request.app.state.a2a_tasks
    task_store[task_id] = {
        "task_id": task_id,
        "skill_id": payload.skill_id,
        "migration_id": run.migration_id,
        "tenant_id": persona.tenant_id,
        "metadata": payload.metadata,
    }

    return A2ATaskResponse(
        task_id=task_id,
        skill_id=payload.skill_id,
        migration_id=run.migration_id,
        status=A2ATaskStatus(
            state=_map_migration_status_to_a2a(run.status),
            message=run.summary or f"Wave {run.current_wave_index} status: {run.status}",
            updated_at=datetime.now(UTC),
        ),
        artifacts=[
            {
                "type": "migration_run",
                "migration_id": run.migration_id,
                "waves_count": len(run.waves),
                "approved_waves": run.approved_waves,
                "total_cost_usd": run.total_cost_usd,
            }
        ],
        metadata=payload.metadata,
    )


@router.get("/tasks/{task_id}", response_model=A2ATaskResponse)
async def get_a2a_task(
    task_id: str,
    request: Request,
    persona: PersonaContext = Depends(get_persona_context),
) -> A2ATaskResponse:
    """Retrieve live status and wave artifacts for an A2A task."""
    task_store: dict[str, dict[str, object]] = request.app.state.a2a_tasks
    record = task_store.get(task_id)
    if record is None or record.get("tenant_id") != persona.tenant_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"A2A task '{task_id}' not found.",
        )

    migration_id = str(record["migration_id"])
    run = await request.app.state.orchestrator.get_run(
        migration_id=migration_id,
        persona=persona,
    )
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Underlying migration '{migration_id}' not found.",
        )

    meta_raw = record.get("metadata")
    meta_dict: dict[str, Any] = dict(meta_raw) if isinstance(meta_raw, dict) else {}

    return A2ATaskResponse(
        task_id=task_id,
        skill_id=str(record["skill_id"]),
        migration_id=migration_id,
        status=A2ATaskStatus(
            state=_map_migration_status_to_a2a(run.status),
            message=run.summary or f"Wave {run.current_wave_index} status: {run.status}",
            updated_at=run.updated_at,
        ),
        artifacts=[
            {
                "type": "migration_run",
                "migration_id": run.migration_id,
                "waves_count": len(run.waves),
                "approved_waves": run.approved_waves,
                "verifications": [v.model_dump(mode="json") for v in run.verifications],
                "total_cost_usd": run.total_cost_usd,
            }
        ],
        metadata=meta_dict,
    )
