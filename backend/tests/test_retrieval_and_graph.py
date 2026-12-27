"""Tests for Docling ETL, Hybrid RLS RAG, FalkorDB Bi-Temporal GraphRAG, and knowledge-mcp."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

from app.core.config import Settings
from app.core.security import ClearanceLevel, PersonaContext, sign_persona_headers
from app.retrieval.docling_etl import DoclingMigrationETL
from app.retrieval.falkor_graph import FalkorGraphClient
from app.retrieval.hybrid_rag import HybridRAGStore
from app.retrieval.knowledge_mcp import create_knowledge_mcp_app


def test_docling_etl_and_hybrid_rag_hierarchical_rls(test_settings: Settings) -> None:
    etl = DoclingMigrationETL(prefer_docling=False)
    store = HybridRAGStore(test_settings, etl=etl)

    kb_dir = Path(test_settings.demo_env_dir) / "knowledge_base"
    if kb_dir.exists():
        count = store.seed_from_directory(kb_dir, tenant_id="global")
        assert count > 0

    # Add explicit tiered test guides to guarantee deterministic RLS assertions
    store.ingest_custom_doc(
        doc_id="pub-pydantic",
        title="Public Pydantic V2 Table",
        content="| Old API | New API |\n|---|---|\n| @validator | @field_validator |\n| .dict() | .model_dump() |",
        tenant_id="acme",
        clearance=ClearanceLevel.PUBLIC,
        track="in_place_upgrade",
        framework="pydantic",
    )
    store.ingest_custom_doc(
        doc_id="internal-patterns",
        title="Internal FastAPI Lifespan Patterns",
        content="Internal service pattern: replace @app.on_event('startup') with asynccontextmanager lifespan.",
        tenant_id="acme",
        clearance=ClearanceLevel.INTERNAL,
        track="in_place_upgrade",
        framework="fastapi",
    )
    store.ingest_custom_doc(
        doc_id="restricted-vault-sdk",
        title="Restricted Vault SDK Migration",
        content="TOP SECRET restricted vault token signer rotation API v2.",
        tenant_id="acme",
        clearance=ClearanceLevel.RESTRICTED,
        track="in_place_upgrade",
        framework="internal_sdk",
    )

    public_user = PersonaContext(tenant_id="acme", clearance=ClearanceLevel.PUBLIC)
    internal_user = PersonaContext(tenant_id="acme", clearance=ClearanceLevel.INTERNAL)
    restricted_user = PersonaContext(tenant_id="acme", clearance=ClearanceLevel.RESTRICTED)
    other_tenant = PersonaContext(tenant_id="rival-corp", clearance=ClearanceLevel.RESTRICTED)

    pub_hits = store.search(query="restricted vault token signer", persona=public_user, top_k=10)
    assert all(h.clearance == "public" for h in pub_hits)
    assert not any(h.doc_id == "restricted-vault-sdk" for h in pub_hits)

    int_hits = store.search(query="restricted vault token signer", persona=internal_user, top_k=10)
    assert all(h.clearance in {"public", "internal"} for h in int_hits)
    assert not any(h.doc_id == "restricted-vault-sdk" for h in int_hits)

    res_hits = store.search(query="restricted vault token signer", persona=restricted_user, top_k=10)
    assert any(h.doc_id == "restricted-vault-sdk" for h in res_hits)

    # Tenant isolation: rival-corp cannot see acme's custom docs
    rival_hits = store.search(query="restricted vault token signer", persona=other_tenant, top_k=10)
    assert not any(h.doc_id == "restricted-vault-sdk" for h in rival_hits)


def test_falkor_bitemporal_graph_python_and_web(test_settings: Settings) -> None:
    graph = FalkorGraphClient(test_settings, try_connect=False)
    t0 = datetime.now(UTC) - timedelta(minutes=10)
    t1 = datetime.now(UTC)

    graph.upsert_node(run_id="run-py", label="Module", node_id="shared/schemas.py", valid_from=t0)
    graph.upsert_node(run_id="run-py", label="Module", node_id="order_service/api.py", valid_from=t0)
    graph.upsert_node(run_id="run-py", label="DeprecatedAPI", node_id="pydantic.validator", valid_from=t0)
    graph.add_edge(run_id="run-py", rel_type="IMPORTS", source_id="order_service/api.py", target_id="shared/schemas.py", valid_from=t0)
    graph.add_edge(run_id="run-py", rel_type="USES_DEPRECATED", source_id="shared/schemas.py", target_id="pydantic.validator", valid_from=t0)

    before = graph.query_impact(run_id="run-py", target_files=["shared/schemas.py"])
    assert len(before["downstream_callers"]) == 1
    assert before["already_migrated_nodes"] == []

    # Mark Wave 1 migrated at t1 -> closes USES_DEPRECATED valid_to & adds Commit/MigrationWave
    graph.mark_wave_migrated(
        run_id="run-py",
        wave_index=1,
        wave_kind="in_place",
        files=["shared/schemas.py"],
        commit_sha="abc123456789",
        at_time=t1,
    )
    after = graph.query_impact(run_id="run-py", target_files=["order_service/api.py"], as_of=t1)
    assert "shared/schemas.py" in after["already_migrated_nodes"]
    assert after["upstream_dependencies"][0]["target_status"] == "migrated"

    # Web graph test
    graph.hydrate_from_extraction(
        run_id="run-web",
        nodes=[
            {"id": "index.html", "label": "Page", "path": "index.html", "route": "/"},
            {"id": "app.js", "label": "Script", "path": "app.js"},
            {"id": "dom:app.js:#cart", "label": "DOMBinding", "selector": "#cart"},
        ],
        edges=[
            {"rel_type": "LOADS_SCRIPT", "source": "index.html", "target": "app.js"},
            {"rel_type": "BINDS_DOM", "source": "app.js", "target": "dom:app.js:#cart"},
        ],
    )
    web_impact = graph.query_impact(run_id="run-web", target_files=["app.js"])
    assert len(web_impact["dom_bindings"]) == 1
    assert len(web_impact["downstream_callers"]) == 1


async def test_knowledge_mcp_http_server_rls(test_settings: Settings) -> None:
    store = HybridRAGStore(test_settings)
    store.ingest_custom_doc(
        doc_id="secret-sdk",
        title="Secret SDK",
        content="Restricted SDK internal token exchange.",
        tenant_id="demo-tenant",
        clearance=ClearanceLevel.RESTRICTED,
    )
    graph = FalkorGraphClient(test_settings, try_connect=False)
    graph.upsert_node(run_id="r1", label="Module", node_id="a.py")

    mcp_app = create_knowledge_mcp_app(settings=test_settings, rag_store=store, graph_client=graph)
    transport = httpx.ASGITransport(app=mcp_app)

    async with httpx.AsyncClient(transport=transport, base_url="http://knowledge-mcp") as client:
        hz = await client.get("/healthz")
        assert hz.status_code == 200
        assert hz.json()["service"] == "knowledge-mcp"

        tools_resp = await client.post(
            "/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        )
        assert tools_resp.status_code == 200
        tool_names = [t["name"] for t in tools_resp.json()["result"]["tools"]]
        assert "search_migration_guides" in tool_names
        assert "query_dependency_graph" in tool_names

        # Public persona cannot retrieve restricted doc
        pub_headers = sign_persona_headers(
            tenant_id="demo-tenant",
            clearance=ClearanceLevel.PUBLIC,
            secret=test_settings.persona_signing_secret.get_secret_value(),
        )
        pub_res = await client.post(
            "/mcp",
            headers=pub_headers,
            json={
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "search_migration_guides",
                    "arguments": {"query": "Secret SDK internal token exchange"},
                },
            },
        )
        pub_data = pub_res.json()["result"]["content"][0]["data"]
        assert not any(d["doc_id"] == "secret-sdk" for d in pub_data)

        # Restricted persona CAN retrieve it
        res_headers = sign_persona_headers(
            tenant_id="demo-tenant",
            clearance=ClearanceLevel.RESTRICTED,
            secret=test_settings.persona_signing_secret.get_secret_value(),
        )
        res_call = await client.post(
            "/mcp",
            headers=res_headers,
            json={
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "search_migration_guides",
                    "arguments": {"query": "Secret SDK internal token exchange"},
                },
            },
        )
        res_data = res_call.json()["result"]["content"][0]["data"]
        assert any(d["doc_id"] == "secret-sdk" for d in res_data)
