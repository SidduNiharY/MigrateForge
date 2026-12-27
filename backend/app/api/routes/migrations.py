"""Migration lifecycle, AG-UI SSE streaming, HITL wave approval, and artifact serving routes."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from fastapi.responses import FileResponse, StreamingResponse

from app.core.security import IdempotencyStore, PersonaContext, get_persona_context
from app.orchestration.graph import MigrationOrchestrator
from app.schemas.migration import (
    MigrationCreateRequest,
    MigrationListResponse,
    MigrationRunResponse,
    MigrationSpec,
    WaveApprovalDecision,
    WaveDecisionResponse,
)

router = APIRouter(prefix="/api/migrations", tags=["migrations"])


def _get_orchestrator(request: Request) -> MigrationOrchestrator:
    return request.app.state.orchestrator


def _get_idempotency_store(request: Request) -> IdempotencyStore:
    return request.app.state.idempotency_store


@router.post("", response_model=MigrationRunResponse, status_code=status.HTTP_201_CREATED)
async def create_migration(
    payload: MigrationCreateRequest,
    request: Request,
    persona: PersonaContext = Depends(get_persona_context),
) -> MigrationRunResponse:
    """Create and launch a multi-wave migration run up to its first HITL checkpoint."""
    orchestrator = _get_orchestrator(request)
    migration_id = payload.migration_id or f"mig-{uuid4().hex[:10]}"
    spec = MigrationSpec(
        migration_id=migration_id,
        target=payload.target,
        blueprint=payload.blueprint,
        routing=payload.routing,
        max_files_per_wave=payload.max_files_per_wave,
        strict_typecheck=payload.strict_typecheck,
    )
    return await orchestrator.start_migration(spec=spec, persona=persona)


@router.get("", response_model=MigrationListResponse)
async def list_migrations(
    request: Request,
    persona: PersonaContext = Depends(get_persona_context),
) -> MigrationListResponse:
    """List migration runs accessible to the current tenant & clearance."""
    orchestrator = _get_orchestrator(request)
    runs = await orchestrator.list_runs(persona=persona)
    return MigrationListResponse(items=runs, migrations=runs, total=len(runs))


@router.get("/{migration_id}", response_model=MigrationRunResponse)
async def get_migration(
    migration_id: str,
    request: Request,
    persona: PersonaContext = Depends(get_persona_context),
) -> MigrationRunResponse:
    """Fetch a single migration run snapshot."""
    orchestrator = _get_orchestrator(request)
    run = await orchestrator.get_run(migration_id=migration_id, persona=persona)
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Migration '{migration_id}' not found or outside tenant/clearance scope.",
        )
    return run


@router.get("/{migration_id}/stream")
async def stream_migration_events(
    migration_id: str,
    request: Request,
    follow: bool = Query(
        default=False,
        description="If true, keeps SSE stream open for future live events until terminal event.",
    ),
    persona: PersonaContext = Depends(get_persona_context),
) -> StreamingResponse:
    """Stream AG-UI protocol events over Server-Sent Events (SSE)."""
    orchestrator = _get_orchestrator(request)
    run = await orchestrator.get_run(migration_id=migration_id, persona=persona)
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Migration '{migration_id}' not found or outside tenant/clearance scope.",
        )

    event_bus = orchestrator.event_bus

    async def event_generator() -> AsyncIterator[str]:
        history = event_bus.history(migration_id)
        last_seq = 0
        for ev in history:
            last_seq = ev.seq
            yield f"id: {ev.seq}\nevent: {ev.type}\ndata: {ev.model_dump_json()}\n\n"

        if not follow or run.status in {"completed", "aborted", "failed"}:
            return

        queue = event_bus.subscribe(migration_id)
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    ev = await asyncio.wait_for(queue.get(), timeout=15.0)
                except TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                if ev is None:
                    break
                if ev.seq <= last_seq:
                    continue
                last_seq = ev.seq
                yield f"id: {ev.seq}\nevent: {ev.type}\ndata: {ev.model_dump_json()}\n\n"
                if ev.type in {"RUN_FINISHED", "RUN_ERROR"}:
                    break
        finally:
            event_bus.unsubscribe(migration_id, queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/{migration_id}/waves/{wave_index}/decision", response_model=WaveDecisionResponse)
async def submit_wave_decision(
    migration_id: str,
    wave_index: int,
    decision: WaveApprovalDecision,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    persona: PersonaContext = Depends(get_persona_context),
) -> WaveDecisionResponse:
    """Apply an engineer HITL approve/revise/reject decision with Idempotency-Key protection."""
    orchestrator = _get_orchestrator(request)
    idem_store = _get_idempotency_store(request)
    endpoint = f"POST /api/migrations/{migration_id}/waves/{wave_index}/decision"
    payload_dict = decision.model_dump(mode="json")

    if idempotency_key:
        cached = idem_store.lookup(
            tenant_id=persona.tenant_id,
            endpoint=endpoint,
            idempotency_key=idempotency_key,
            payload=payload_dict,
        )
        if cached is not None:
            replayed = WaveDecisionResponse.model_validate(cached.response_body)
            return replayed.model_copy(update={"idempotent_replay": True})

    try:
        updated_run = await orchestrator.resume_wave_decision(
            migration_id=migration_id,
            wave_index=wave_index,
            decision=decision,
            persona=persona,
        )
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    response_model = WaveDecisionResponse(
        migration_id=migration_id,
        wave_index=wave_index,
        action=decision.action,
        run=updated_run,
        idempotent_replay=False,
    )

    if idempotency_key:
        idem_store.store(
            tenant_id=persona.tenant_id,
            endpoint=endpoint,
            idempotency_key=idempotency_key,
            payload=payload_dict,
            status_code=status.HTTP_200_OK,
            response_body=response_model.model_dump(mode="json"),
        )

    return response_model


@router.get("/{migration_id}/artifacts/{artifact_path:path}")
async def get_migration_artifact(
    migration_id: str,
    artifact_path: str,
    request: Request,
    persona: PersonaContext = Depends(get_persona_context),
) -> FileResponse:
    """Serve Playwright screenshots and wave artifacts safely (blocks path traversal)."""
    orchestrator = _get_orchestrator(request)
    run = await orchestrator.get_run(migration_id=migration_id, persona=persona)
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Migration '{migration_id}' not found.",
        )

    base_dir = (Path(request.app.state.settings.artifacts_dir) / migration_id).resolve()
    target = (base_dir / artifact_path).resolve()

    # Strict path traversal protection
    try:
        target.relative_to(base_dir)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Path traversal outside migration artifacts directory is forbidden.",
        ) from exc

    if not target.exists() or not target.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Artifact '{artifact_path}' not found.",
        )

    return FileResponse(path=target)
