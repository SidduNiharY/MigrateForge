"""FastAPI integration tests covering health, metrics, providers, 10 scenarios, custom doc upload,
migrations lifecycle, AG-UI SSE stream, Idempotency-Key, artifacts, and A2A routes.
"""

from __future__ import annotations

import json

import httpx


async def test_health_metrics_agent_card_providers_and_scenarios(
    api_client: httpx.AsyncClient,
) -> None:
    hz = await api_client.get("/healthz")
    assert hz.status_code == 200
    assert hz.json()["status"] == "ok"

    rz = await api_client.get("/readyz")
    assert rz.status_code == 200
    assert rz.json()["database_ok"] is True

    metrics = await api_client.get("/metrics")
    assert metrics.status_code == 200
    assert "migrateforge_" in metrics.text

    card = await api_client.get("/.well-known/agent-card.json")
    assert card.status_code == 200
    assert card.json()["name"] == "MigrateForge"
    assert len(card.json()["skills"]) == 3

    providers = await api_client.get("/api/providers")
    assert providers.status_code == 200
    assert "sk-ant-test-secret" not in providers.text
    assert "sk-proj-test-secret" not in providers.text
    assert providers.json()["embeddings_dimensions"] == 768

    scenarios = await api_client.get("/api/scenarios")
    assert scenarios.status_code == 200
    items = scenarios.json()["scenarios"]
    assert len(items) == 10
    assert sum(1 for s in items if s["track"] == "in_place_upgrade") == 7
    assert sum(1 for s in items if s["track"] == "framework_modernization") == 3


async def test_custom_doc_upload_json_multipart_and_clearance_guard(
    api_client: httpx.AsyncClient,
    signed_headers: dict[str, str],
) -> None:
    # JSON upload
    res_json = await api_client.post(
        "/api/docs/upload",
        headers=signed_headers,
        json={
            "title": "Internal Auth SDK v2",
            "content": "| Old | New |\n|---|---|\n| legacy_auth() | modern_auth() |",
            "track": "custom",
            "framework": "auth_sdk",
            "clearance": "internal",
        },
    )
    assert res_json.status_code == 201
    assert res_json.json()["chunks_indexed"] >= 1
    assert res_json.json()["embeddings_dimensions"] == 768

    # Multipart upload
    res_mp = await api_client.post(
        "/api/docs/upload",
        headers=signed_headers,
        files={"file": ("custom_guide.md", b"# Guide\nUse new_api() instead of old_api().", "text/markdown")},
        data={"title": "Multipart Custom Guide", "track": "custom", "clearance": "public"},
    )
    assert res_mp.status_code == 201
    assert res_mp.json()["title"] == "Multipart Custom Guide"

    # Privilege escalation blocked (internal persona trying to upload restricted doc)
    res_forbidden = await api_client.post(
        "/api/docs/upload",
        headers=signed_headers,
        json={
            "title": "Escalated Doc",
            "content": "Should fail.",
            "clearance": "restricted",
        },
    )
    assert res_forbidden.status_code == 403


async def test_migration_api_idempotency_sse_and_artifacts(
    api_client: httpx.AsyncClient,
    signed_headers: dict[str, str],
) -> None:
    create_resp = await api_client.post(
        "/api/migrations",
        headers=signed_headers,
        json={
            "migration_id": "mig-api-web-08",
            "target": {
                "source_type": "demo_scenario",
                "scenario_id": "scenario/08-html-css-js-to-react-vite",
            },
            "blueprint": {
                "track": "framework_modernization",
                "preset_id": "html-to-react-vite",
                "frontend_options": {
                    "framework": "react_vite",
                    "language": "ts",
                    "styling": "tailwind",
                    "state_lib": "context",
                    "output_dir": "modernized",
                    "include_cutover_wave": False,
                },
            },
        },
    )
    assert create_resp.status_code == 201
    run_data = create_resp.json()
    assert run_data["migration_id"] == "mig-api-web-08"
    assert run_data["status"] == "awaiting_hitl"
    assert run_data["current_wave_index"] == 1

    # List & Get migrations
    list_resp = await api_client.get("/api/migrations", headers=signed_headers)
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] >= 1

    get_resp = await api_client.get("/api/migrations/mig-api-web-08", headers=signed_headers)
    assert get_resp.status_code == 200

    # AG-UI SSE stream returns valid events
    sse_resp = await api_client.get("/api/migrations/mig-api-web-08/stream", headers=signed_headers)
    assert sse_resp.status_code == 200
    assert "text/event-stream" in sse_resp.headers["content-type"]
    event_types: list[str] = []
    for line in sse_resp.text.splitlines():
        if line.startswith("data: "):
            parsed = json.loads(line[6:])
            event_types.append(parsed["type"])
    assert "RUN_STARTED" in event_types
    assert "WAVE_DAG" in event_types
    assert "COST_UPDATE" in event_types
    assert "HITL_INTERRUPT" in event_types

    # Approve Wave 1 with Idempotency-Key
    idem_headers = {**signed_headers, "Idempotency-Key": "wave-1-approve-key-001"}
    dec1 = await api_client.post(
        "/api/migrations/mig-api-web-08/waves/1/decision",
        headers=idem_headers,
        json={"action": "approve", "reviewer_notes": "LGTM"},
    )
    assert dec1.status_code == 200
    assert dec1.json()["idempotent_replay"] is False
    assert dec1.json()["run"]["current_wave_index"] == 2

    # Replay with SAME Idempotency-Key + same payload -> idempotent replay (no double commit!)
    dec1_replay = await api_client.post(
        "/api/migrations/mig-api-web-08/waves/1/decision",
        headers=idem_headers,
        json={"action": "approve", "reviewer_notes": "LGTM"},
    )
    assert dec1_replay.status_code == 200
    assert dec1_replay.json()["idempotent_replay"] is True

    # Replay with SAME Idempotency-Key + DIFFERENT payload -> 409 Conflict
    dec1_conflict = await api_client.post(
        "/api/migrations/mig-api-web-08/waves/1/decision",
        headers=idem_headers,
        json={"action": "reject", "reviewer_notes": "Changed mind"},
    )
    assert dec1_conflict.status_code == 409

    # Approve Wave 2 -> reaches Wave 3 (components) which generates PNG screenshots!
    dec2 = await api_client.post(
        "/api/migrations/mig-api-web-08/waves/2/decision",
        headers=signed_headers,
        json={"action": "approve"},
    )
    assert dec2.status_code == 200
    w3_verif = next(v for v in dec2.json()["run"]["verifications"] if v["wave_index"] == 3)
    assert len(w3_verif["screenshot_pairs"]) == 2
    img_url = w3_verif["screenshot_pairs"][0]["legacy_image_url"]

    img_resp = await api_client.get(img_url, headers=signed_headers)
    assert img_resp.status_code == 200
    assert img_resp.content.startswith(b"\x89PNG")

    # Path traversal attempt blocked with 403/404
    traversal = await api_client.get(
        "/api/migrations/mig-api-web-08/artifacts/../../pyproject.toml",
        headers=signed_headers,
    )
    assert traversal.status_code in {403, 404}


async def test_a2a_task_create_and_get(
    api_client: httpx.AsyncClient,
    signed_headers: dict[str, str],
) -> None:
    create = await api_client.post(
        "/api/a2a/tasks",
        headers=signed_headers,
        json={
            "skill_id": "run-python-upgrade-waves",
            "migration": {
                "target": {
                    "source_type": "demo_scenario",
                    "scenario_id": "scenario/01-pydantic-v1-to-v2",
                },
                "blueprint": {
                    "track": "in_place_upgrade",
                    "preset_id": "pydantic-v1-to-v2",
                },
            },
            "metadata": {"caller": "platform-orchestrator"},
        },
    )
    assert create.status_code == 201
    body = create.json()
    assert body["status"]["state"] == "input-required"
    task_id = body["task_id"]

    fetched = await api_client.get(f"/api/a2a/tasks/{task_id}", headers=signed_headers)
    assert fetched.status_code == 200
    assert fetched.json()["task_id"] == task_id
    assert fetched.json()["migration_id"] == body["migration_id"]
