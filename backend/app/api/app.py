"""FastAPI application factory assembling all MigrateForge services & routers."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import a2a, docs, health, migrations, providers
from app.core.config import Settings, get_settings
from app.core.llm_router import MultiProviderLLMRouter
from app.core.security import IdempotencyStore
from app.core.telemetry import configure_logging
from app.db.session import DatabaseManager
from app.orchestration.graph import MigrationOrchestrator
from app.orchestration.mcp_client import RustRepoMCPClient
from app.orchestration.sandbox import SandboxRunner, create_sandbox_runner
from app.retrieval.falkor_graph import FalkorGraphClient
from app.retrieval.hybrid_rag import HybridRAGStore


def create_app(
    *,
    settings: Settings | None = None,
    orchestrator: MigrationOrchestrator | None = None,
    llm_router: MultiProviderLLMRouter | None = None,
    sandbox_runner: SandboxRunner | None = None,
) -> FastAPI:
    """Build and wire the MigrateForge FastAPI application."""
    cfg = settings or get_settings()
    configure_logging(debug=cfg.debug)

    db_manager = DatabaseManager(cfg)

    if orchestrator is None:
        rag_store = HybridRAGStore(cfg)
        kb_dir = Path(cfg.demo_env_dir) / "knowledge_base"
        if kb_dir.exists():
            rag_store.seed_from_directory(kb_dir, tenant_id="global")
        graph_client = FalkorGraphClient(cfg, try_connect=cfg.connect_falkordb)
        mcp_client = RustRepoMCPClient(
            cfg,
            prefer_remote=cfg.prefer_remote_mcp,
        )
        orch = MigrationOrchestrator(
            cfg,
            llm_router=llm_router or MultiProviderLLMRouter(cfg),
            rag_store=rag_store,
            graph_client=graph_client,
            mcp_client=mcp_client,
            sandbox_runner=sandbox_runner or create_sandbox_runner(cfg),
        )
    else:
        orch = orchestrator

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        await db_manager.initialize()
        yield
        await db_manager.close()

    app = FastAPI(
        title="MigrateForge API",
        description=(
            "Autonomous Multi-Track Codebase Migration Studio — Multi-Provider LLM Router, "
            "Hybrid RLS RAG, FalkorDB Bi-Temporal GraphRAG, LangGraph v1 Multi-Wave HITL Engine, "
            "AG-UI SSE Streaming, and A2A Protocol."
        ),
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.state.settings = cfg
    app.state.db = db_manager
    app.state.orchestrator = orch
    app.state.idempotency_store = IdempotencyStore()
    app.state.a2a_tasks = {}

    app.include_router(health.router)
    app.include_router(providers.router)
    app.include_router(docs.router)
    app.include_router(migrations.router)
    app.include_router(a2a.router)

    return app
