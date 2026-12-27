"""Health, readiness, Prometheus /metrics, and A2A /.well-known/agent-card.json routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request, Response

from app.core.telemetry import render_prometheus_metrics
from app.schemas.a2a import AgentCapabilities, AgentCard, AgentSkill

router = APIRouter(tags=["system"])


@router.get("/healthz")
async def healthz() -> dict[str, str]:
    """Liveness probe."""
    return {"status": "ok", "service": "migrateforge-backend"}


@router.get("/readyz")
async def readyz(request: Request) -> dict[str, Any]:
    """Readiness probe verifying database, knowledge base, and orchestrator state."""
    db_ok = await request.app.state.db.healthcheck()
    rag_chunks = request.app.state.orchestrator.rag_store.chunk_count
    return {
        "status": "ready" if db_ok else "degraded",
        "database_ok": db_ok,
        "indexed_guide_chunks": rag_chunks,
        "falkordb_live": request.app.state.orchestrator.graph_client.is_live,
    }


@router.get("/metrics")
async def prometheus_metrics() -> Response:
    """Prometheus scrape endpoint exposing migration, LLM cost, sandbox, and security metrics."""
    payload, content_type = render_prometheus_metrics()
    return Response(content=payload, media_type=content_type)


@router.get("/.well-known/agent-card.json", response_model=AgentCard)
async def agent_card(request: Request) -> AgentCard:
    """A2A AgentCard discovery document."""
    settings = request.app.state.settings
    return AgentCard(
        url=settings.public_base_url,
        capabilities=AgentCapabilities(
            streaming=True,
            push_notifications=False,
            state_transition_history=True,
            hitl_interrupts=True,
        ),
        skills=[
            AgentSkill(
                id="run-python-upgrade-waves",
                name="Track A — Python In-Place Upgrade Waves",
                description="Dependency-ordered SCC-condensed wave upgrades for Pydantic V2, SQLAlchemy 2.0, FastAPI lifespan, datetime UTC, and Python 3.12 typing.",
                tags=["python", "ast-grep", "pydantic", "sqlalchemy", "fastapi"],
            ),
            AgentSkill(
                id="run-frontend-modernization-waves",
                name="Track B — Frontend Modernization Waves",
                description="Side-by-side HTML/CSS/JS & jQuery -> React + Vite or Next.js App Router migrations with 3-layer static/Playwright/screenshot verification and optional Cutover wave.",
                tags=["web", "react", "nextjs", "vite", "playwright"],
            ),
            AgentSkill(
                id="run-custom-migration",
                name="Custom Migration Mode",
                description="User-guided wave migration grounded in uploaded custom migration guides and strict offline sandbox verification.",
                tags=["custom", "rag", "hitl"],
            ),
        ],
    )
