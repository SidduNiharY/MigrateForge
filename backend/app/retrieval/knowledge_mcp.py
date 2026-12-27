"""Streamable HTTP Python MCP Server (`knowledge-mcp`, port 8082).

Exposes two MCP tools over JSON-RPC 2.0 at POST /mcp:
- `search_migration_guides` (RLS-enforced Hybrid RAG + 768d vectors + reranker)
- `query_dependency_graph` (Bi-temporal FalkorDB dependency & wave status query)

Reads out-of-band Persona headers (`X-MigrateForge-Tenant`, `X-MigrateForge-Clearance`,
`X-MigrateForge-Signature`) so tenant & clearance boundaries are never controlled by the LLM.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI
from pydantic import BaseModel, Field

from app.core.config import Settings, get_settings
from app.core.security import PersonaContext, get_persona_context
from app.retrieval.falkor_graph import FalkorGraphClient
from app.retrieval.hybrid_rag import HybridRAGStore

MCP_TOOLS_SPEC: list[dict[str, Any]] = [
    {
        "name": "search_migration_guides",
        "description": (
            "Search Docling-parsed migration guides and breaking-change tables using "
            "Hybrid FTS + 768d Cosine + RRF + Reranker with strict hierarchical RLS."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "top_k": {"type": "integer", "default": 5},
                "track": {"type": "string"},
                "framework": {"type": "string"},
                "doc_ids": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["query"],
        },
    },
    {
        "name": "query_dependency_graph",
        "description": (
            "Query bi-temporal FalkorDB Python/Web dependency graph for upstream dependencies, "
            "downstream callers, DOM bindings, and already-migrated nodes."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "run_id": {"type": "string"},
                "target_files": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["run_id", "target_files"],
        },
    },
]


class MCPJsonRpcRequest(BaseModel):
    """MCP Streamable HTTP JSON-RPC 2.0 request envelope."""

    jsonrpc: str = "2.0"
    id: str | int | None = None
    method: str
    params: dict[str, Any] = Field(default_factory=dict)


def create_knowledge_mcp_app(
    *,
    settings: Settings | None = None,
    rag_store: HybridRAGStore | None = None,
    graph_client: FalkorGraphClient | None = None,
) -> FastAPI:
    """Create the Streamable HTTP knowledge-mcp FastAPI application."""
    cfg = settings or get_settings()
    store = rag_store or HybridRAGStore(cfg)
    if store.chunk_count == 0:
        kb_dir = Path(cfg.demo_env_dir) / "knowledge_base"
        if kb_dir.exists():
            store.seed_from_directory(kb_dir, tenant_id="global")

    graph = graph_client or FalkorGraphClient(cfg, try_connect=False)

    mcp_app = FastAPI(title="MigrateForge knowledge-mcp", version="0.1.0")
    mcp_app.state.settings = cfg
    mcp_app.state.rag_store = store
    mcp_app.state.graph_client = graph

    @mcp_app.get("/healthz")
    async def healthz() -> dict[str, Any]:
        return {
            "status": "ok",
            "service": "knowledge-mcp",
            "indexed_chunks": store.chunk_count,
            "falkordb_live": graph.is_live,
        }

    @mcp_app.post("/mcp")
    async def handle_mcp(
        rpc: MCPJsonRpcRequest,
        persona: PersonaContext = Depends(get_persona_context),
    ) -> dict[str, Any]:
        if rpc.method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": rpc.id,
                "result": {
                    "protocolVersion": "2025-03-26",
                    "serverInfo": {"name": "knowledge-mcp", "version": "0.1.0"},
                    "capabilities": {"tools": {}},
                },
            }

        if rpc.method == "tools/list":
            return {
                "jsonrpc": "2.0",
                "id": rpc.id,
                "result": {"tools": MCP_TOOLS_SPEC},
            }

        if rpc.method == "tools/call":
            tool_name = str(rpc.params.get("name", ""))
            args = rpc.params.get("arguments") or {}

            if tool_name == "search_migration_guides":
                hits = store.search(
                    query=str(args.get("query", "")),
                    persona=persona,
                    top_k=int(args.get("top_k", 5)),
                    track=args.get("track"),
                    framework=args.get("framework"),
                    doc_ids=args.get("doc_ids"),
                )
                return {
                    "jsonrpc": "2.0",
                    "id": rpc.id,
                    "result": {
                        "content": [
                            {
                                "type": "json",
                                "data": [
                                    {
                                        "chunk_id": h.chunk_id,
                                        "doc_id": h.doc_id,
                                        "title": h.title,
                                        "section_heading": h.section_heading,
                                        "clearance": h.clearance,
                                        "score": h.score,
                                        "content": h.content,
                                    }
                                    for h in hits
                                ],
                            }
                        ],
                        "isError": False,
                    },
                }

            if tool_name == "query_dependency_graph":
                impact = graph.query_impact(
                    run_id=str(args.get("run_id", "")),
                    target_files=[str(f) for f in args.get("target_files", [])],
                )
                return {
                    "jsonrpc": "2.0",
                    "id": rpc.id,
                    "result": {
                        "content": [{"type": "json", "data": impact}],
                        "isError": False,
                    },
                }

            return {
                "jsonrpc": "2.0",
                "id": rpc.id,
                "error": {"code": -32601, "message": f"Unknown tool: {tool_name}"},
            }

        return {
            "jsonrpc": "2.0",
            "id": rpc.id,
            "error": {"code": -32601, "message": f"Unsupported MCP method: {rpc.method}"},
        }

    return mcp_app


app = create_knowledge_mcp_app()
