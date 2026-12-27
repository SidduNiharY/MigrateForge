"""Custom migration document upload endpoint (Docling ETL + 768d embeddings + RLS)."""

from __future__ import annotations

from typing import cast
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status

from app.core.llm_router import LocalPinnedEmbeddings
from app.core.security import ClearanceLevel, PersonaContext, clearance_rank, get_persona_context
from app.schemas.migration import (
    ClearanceName,
    CustomDocUploadRequest,
    CustomDocUploadResponse,
    MigrationTrack,
)

router = APIRouter(prefix="/api/docs", tags=["knowledge"])


@router.post(
    "/upload",
    response_model=CustomDocUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_custom_doc(
    request: Request,
    persona: PersonaContext = Depends(get_persona_context),
    file: UploadFile | None = File(default=None),
    title: str | None = Form(default=None),
    track: MigrationTrack = Form(default="custom"),
    framework: str = Form(default="custom"),
    clearance: ClearanceName | None = Form(default=None),
) -> CustomDocUploadResponse:
    """Upload a custom migration guide (multipart file OR application/json) into Hybrid RAG."""
    content_type = (request.headers.get("content-type") or "").lower()

    if "application/json" in content_type:
        body = await request.json()
        parsed = CustomDocUploadRequest.model_validate(body)
        doc_title = parsed.title
        doc_content = parsed.content
        doc_track = parsed.track
        doc_framework = parsed.framework
        doc_clearance = parsed.clearance
    elif file is not None:
        raw_bytes = await file.read()
        if not raw_bytes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded file is empty.",
            )
        doc_content = raw_bytes.decode("utf-8", errors="ignore")
        doc_title = title or (file.filename or "Custom Migration Guide")
        doc_track = track
        doc_framework = framework
        doc_clearance: ClearanceName = clearance or cast(ClearanceName, persona.clearance.value)
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide either a multipart 'file' upload or an application/json body.",
        )

    # Prevent privilege escalation: user cannot tag a doc above their own persona clearance
    if clearance_rank(doc_clearance) > clearance_rank(persona.clearance):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Cannot upload document with clearance '{doc_clearance}' "
                f"exceeding persona clearance '{persona.clearance.value}'."
            ),
        )

    doc_id = f"custom-{uuid4().hex[:10]}"
    rag_store = request.app.state.orchestrator.rag_store
    chunks_indexed = rag_store.ingest_custom_doc(
        doc_id=doc_id,
        title=doc_title,
        content=doc_content,
        tenant_id=persona.tenant_id,
        clearance=ClearanceLevel(doc_clearance),
        track=doc_track,
        framework=doc_framework,
    )

    return CustomDocUploadResponse(
        doc_id=doc_id,
        title=doc_title,
        chunks_indexed=chunks_indexed,
        clearance=doc_clearance,
        tenant_id=persona.tenant_id,
        embeddings_dimensions=LocalPinnedEmbeddings.DIMENSIONS,
    )
