use axum::body::Body;
use axum::http::{Request, StatusCode};
use migrate_repo_mcp::{build_router, AppState};
use serde_json::{json, Value};
use std::fs;
use std::sync::Arc;
use tempfile::TempDir;
use tower::ServiceExt;

async fn post_mcp(app: &axum::Router, body: Value) -> (StatusCode, Value) {
    let req = Request::builder()
        .method("POST")
        .uri("/mcp")
        .header("content-type", "application/json")
        .header("x-tenant-id", "tenant-acme")
        .header("x-clearance", "internal")
        .header("x-run-id", "run-test-1")
        .body(Body::from(body.to_string()))
        .unwrap();

    let resp = app.clone().oneshot(req).await.unwrap();
    let status = resp.status();
    let bytes = axum::body::to_bytes(resp.into_body(), usize::MAX)
        .await
        .unwrap();
    let parsed: Value = serde_json::from_slice(&bytes).unwrap_or_else(|_| json!({}));
    (status, parsed)
}

#[tokio::test]
async fn healthz_metrics_and_mcp_protocol_dispatch() {
    let workspaces_dir = TempDir::new().unwrap();
    let source_dir = TempDir::new().unwrap();

    fs::write(
        source_dir.path().join("schemas.py"),
        "from pydantic import BaseModel, validator\nclass Order(BaseModel):\n    class Config:\n        orm_mode = True\n    @validator('x')\n    def v(cls, x):\n        return x\n",
    )
    .unwrap();
    fs::write(
        source_dir.path().join("api.py"),
        "import schemas\ndef dump(o):\n    return o.dict()\n",
    )
    .unwrap();

    let state = Arc::new(AppState {
        prometheus: None,
        workspaces_root: Some(workspaces_dir.path().display().to_string()),
        demo_env_root: None,
    });
    let app = build_router(state);

    // 1. GET /healthz
    let resp = app
        .clone()
        .oneshot(
            Request::builder()
                .uri("/healthz")
                .body(Body::empty())
                .unwrap(),
        )
        .await
        .unwrap();
    assert_eq!(resp.status(), StatusCode::OK);
    let body = axum::body::to_bytes(resp.into_body(), usize::MAX)
        .await
        .unwrap();
    let health: Value = serde_json::from_slice(&body).unwrap();
    assert_eq!(health["status"], "ok");
    assert_eq!(health["service"], "migrate-repo-mcp");
    assert_eq!(health["tools"].as_array().unwrap().len(), 7);

    // 2. GET /metrics
    let resp = app
        .clone()
        .oneshot(
            Request::builder()
                .uri("/metrics")
                .body(Body::empty())
                .unwrap(),
        )
        .await
        .unwrap();
    assert_eq!(resp.status(), StatusCode::OK);

    // 3. GET /mcp -> 405
    let resp = app
        .clone()
        .oneshot(Request::builder().uri("/mcp").body(Body::empty()).unwrap())
        .await
        .unwrap();
    assert_eq!(resp.status(), StatusCode::METHOD_NOT_ALLOWED);

    // 4. POST /mcp initialize
    let (status, init) = post_mcp(
        &app,
        json!({
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": { "name": "test-client", "version": "1.0" }
            }
        }),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    assert_eq!(init["result"]["serverInfo"]["name"], "migrate-repo-mcp");

    // 5. POST /mcp tools/list -> all 5 tools
    let (status, list) = post_mcp(
        &app,
        json!({
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/list",
            "params": {}
        }),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let tool_names: Vec<&str> = list["result"]["tools"]
        .as_array()
        .unwrap()
        .iter()
        .map(|t| t["name"].as_str().unwrap())
        .collect();
    assert_eq!(
        tool_names,
        vec![
            "prepare_workspace",
            "scan_patterns",
            "extract_dependency_graph",
            "compute_migration_waves",
            "verify_wave_diff",
            "apply_wave_diff",
            "commit_wave"
        ]
    );

    // 6. tools/call: prepare_workspace
    let (status, prep) = post_mcp(
        &app,
        json!({
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "prepare_workspace",
                "arguments": {
                    "migration_id": "mcp-http-test",
                    "source": {
                        "source_type": "local_path",
                        "local_path": source_dir.path().display().to_string(),
                        "base_ref": "HEAD"
                    }
                }
            }
        }),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    assert_eq!(prep["result"]["isError"], false);
    let ws_path = prep["result"]["structuredContent"]["workspace_path"]
        .as_str()
        .unwrap()
        .to_string();
    assert_eq!(
        prep["result"]["structuredContent"]["branch_name"],
        "migrateforge/mcp-http-test"
    );

    // 7. tools/call: scan_patterns
    let (status, scan) = post_mcp(
        &app,
        json!({
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {
                "name": "scan_patterns",
                "arguments": {
                    "root_path": ws_path,
                    "ruleset_id": "pydantic-v1-to-v2",
                    "languages": ["python"]
                }
            }
        }),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    assert_eq!(scan["result"]["structuredContent"]["total_hits"], 3);

    // 8. tools/call: extract_dependency_graph
    let (status, graph) = post_mcp(
        &app,
        json!({
            "jsonrpc": "2.0",
            "id": 5,
            "method": "tools/call",
            "params": {
                "name": "extract_dependency_graph",
                "arguments": {
                    "track": "in_place_upgrade",
                    "root_path": ws_path
                }
            }
        }),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    assert!(!graph["result"]["structuredContent"]["edges"]
        .as_array()
        .unwrap()
        .is_empty());

    // 9. tools/call: compute_migration_waves
    let (status, waves) = post_mcp(
        &app,
        json!({
            "jsonrpc": "2.0",
            "id": 6,
            "method": "tools/call",
            "params": {
                "name": "compute_migration_waves",
                "arguments": {
                    "track": "in_place_upgrade",
                    "root_path": ws_path,
                    "max_files_per_wave": 2,
                    "ruleset_id": "pydantic-v1-to-v2"
                }
            }
        }),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let wave_arr = waves["result"]["structuredContent"]["waves"]
        .as_array()
        .unwrap();
    assert_eq!(wave_arr.len(), 2);
    assert_eq!(wave_arr[0]["files"], json!(["schemas.py"]));
    assert_eq!(wave_arr[1]["files"], json!(["api.py"]));

    // 10. tools/call: verify_wave_diff (anti-cheat rejection)
    let (status, verify) = post_mcp(
        &app,
        json!({
            "jsonrpc": "2.0",
            "id": 7,
            "method": "tools/call",
            "params": {
                "name": "verify_wave_diff",
                "arguments": {
                    "wave_files": ["schemas.py"],
                    "git_diff": "diff --git a/schemas.py b/schemas.py\n--- a/schemas.py\n+++ b/schemas.py\n@@ -1 +1,2 @@\n x = 1\n+y = 2  # type: ignore\n",
                    "ruleset_id": "pydantic-v1-to-v2",
                    "track": "in_place_upgrade"
                }
            }
        }),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    assert_eq!(verify["result"]["structuredContent"]["passed"], false);
    assert_eq!(
        verify["result"]["structuredContent"]["no_new_suppressions"],
        false
    );

    // 11. tools/call: apply_wave_diff (apply + revert) & commit_wave
    let good_diff = "diff --git a/api.py b/api.py\n--- a/api.py\n+++ b/api.py\n@@ -1,3 +1,3 @@\n import schemas\n def dump(o):\n-    return o.dict()\n+    return o.model_dump()\n";
    let (status, applied) = post_mcp(
        &app,
        json!({
            "jsonrpc": "2.0",
            "id": 8,
            "method": "tools/call",
            "params": {
                "name": "apply_wave_diff",
                "arguments": {
                    "workspace_path": ws_path,
                    "git_diff": good_diff,
                    "revert": false
                }
            }
        }),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    assert_eq!(applied["result"]["structuredContent"]["applied"], true);

    let (status, committed) = post_mcp(
        &app,
        json!({
            "jsonrpc": "2.0",
            "id": 9,
            "method": "tools/call",
            "params": {
                "name": "commit_wave",
                "arguments": {
                    "workspace_path": ws_path,
                    "wave_index": 2,
                    "message": "feat(wave-2): upgrade api.py",
                    "files": ["api.py"]
                }
            }
        }),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    assert_eq!(committed["result"]["structuredContent"]["committed"], true);
    assert_eq!(
        committed["result"]["structuredContent"]["remote_push_disabled"],
        true
    );
}
