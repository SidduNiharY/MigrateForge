use axum::extract::State;
use axum::http::{HeaderMap, HeaderValue, StatusCode};
use axum::response::{IntoResponse, Response};
use axum::routing::{get, post};
use axum::{Json, Router};
use metrics::{counter, histogram};
use metrics_exporter_prometheus::PrometheusHandle;
use migrate_core::{
    apply_wave_diff, commit_wave_request, compute_migration_waves, extract_dependency_graph,
    prepare_workspace, scan_patterns, verify_wave_diff, ApplyWaveDiffRequest, CommitWaveRequest,
    ComputeWavesRequest, ExtractGraphRequest, PrepareWorkspaceRequest, ScanPatternsRequest,
    VerifyWaveDiffRequest,
};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::sync::Arc;
use std::time::Instant;
use tower_http::cors::CorsLayer;
use tower_http::trace::TraceLayer;
use tracing::{info, warn};
use uuid::Uuid;

pub const SERVER_NAME: &str = "migrate-repo-mcp";
pub const SERVER_VERSION: &str = env!("CARGO_PKG_VERSION");
pub const MCP_PROTOCOL_VERSION: &str = "2025-03-26";

#[derive(Clone)]
pub struct AppState {
    pub prometheus: Option<PrometheusHandle>,
    pub workspaces_root: Option<String>,
    pub demo_env_root: Option<String>,
}

impl Default for AppState {
    fn default() -> Self {
        Self {
            prometheus: None,
            workspaces_root: std::env::var("MIGRATEFORGE_WORKSPACES_DIR").ok(),
            demo_env_root: std::env::var("MIGRATEFORGE_DEMO_ENV_DIR").ok(),
        }
    }
}

pub fn build_router(state: Arc<AppState>) -> Router {
    Router::new()
        .route("/healthz", get(healthz))
        .route("/metrics", get(metrics_handler))
        .route("/mcp", post(mcp_handler).get(mcp_get_not_allowed))
        .layer(CorsLayer::permissive())
        .layer(TraceLayer::new_for_http())
        .with_state(state)
}

async fn healthz() -> Json<Value> {
    Json(json!({
        "status": "ok",
        "service": SERVER_NAME,
        "version": SERVER_VERSION,
        "protocol": "mcp-streamable-http",
        "protocol_version": MCP_PROTOCOL_VERSION,
        "tools": [
            "prepare_workspace",
            "scan_patterns",
            "extract_dependency_graph",
            "compute_migration_waves",
            "verify_wave_diff",
            "apply_wave_diff",
            "commit_wave"
        ]
    }))
}

async fn metrics_handler(State(state): State<Arc<AppState>>) -> Response {
    let body = match &state.prometheus {
        Some(handle) => handle.render(),
        None => "# migrate-repo-mcp prometheus exporter not initialized\n".to_string(),
    };
    (
        StatusCode::OK,
        [("content-type", "text/plain; version=0.0.4; charset=utf-8")],
        body,
    )
        .into_response()
}

async fn mcp_get_not_allowed() -> Response {
    (
        StatusCode::METHOD_NOT_ALLOWED,
        [("allow", "POST")],
        Json(json!({
            "error": "Streamable HTTP MCP endpoint accepts POST JSON-RPC 2.0 requests"
        })),
    )
        .into_response()
}

#[derive(Debug, Deserialize)]
struct JsonRpcRequest {
    jsonrpc: String,
    #[serde(default)]
    id: Option<Value>,
    method: String,
    #[serde(default)]
    params: Value,
}

#[derive(Debug, Serialize)]
struct JsonRpcResponse {
    jsonrpc: &'static str,
    id: Value,
    #[serde(skip_serializing_if = "Option::is_none")]
    result: Option<Value>,
    #[serde(skip_serializing_if = "Option::is_none")]
    error: Option<JsonRpcError>,
}

#[derive(Debug, Serialize)]
struct JsonRpcError {
    code: i32,
    message: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    data: Option<Value>,
}

impl JsonRpcResponse {
    fn ok(id: Value, result: Value) -> Self {
        Self {
            jsonrpc: "2.0",
            id,
            result: Some(result),
            error: None,
        }
    }

    fn err(id: Value, code: i32, message: impl Into<String>, data: Option<Value>) -> Self {
        Self {
            jsonrpc: "2.0",
            id,
            result: None,
            error: Some(JsonRpcError {
                code,
                message: message.into(),
                data,
            }),
        }
    }
}

async fn mcp_handler(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    Json(req): Json<JsonRpcRequest>,
) -> Response {
    let tenant_id = headers
        .get("x-tenant-id")
        .and_then(|v| v.to_str().ok())
        .unwrap_or("default");
    let clearance = headers
        .get("x-clearance")
        .and_then(|v| v.to_str().ok())
        .unwrap_or("internal");
    let run_id = headers
        .get("x-run-id")
        .and_then(|v| v.to_str().ok())
        .unwrap_or("none");

    let session_id = headers
        .get("mcp-session-id")
        .and_then(|v| v.to_str().ok())
        .map(ToString::to_string)
        .unwrap_or_else(|| Uuid::new_v4().to_string());

    counter!("mcp_requests_total", "method" => req.method.clone()).increment(1);
    info!(
        method = %req.method,
        tenant_id = %tenant_id,
        clearance = %clearance,
        run_id = %run_id,
        "handling MCP request"
    );

    if req.jsonrpc != "2.0" {
        return json_rpc_response(
            StatusCode::BAD_REQUEST,
            &session_id,
            JsonRpcResponse::err(
                req.id.unwrap_or(Value::Null),
                -32600,
                "Invalid Request: jsonrpc must be '2.0'",
                None,
            ),
        );
    }

    // Notifications have no `id` and expect 202 Accepted
    if req.method == "notifications/initialized" && req.id.is_none() {
        return (StatusCode::ACCEPTED, [("mcp-session-id", session_id)]).into_response();
    }

    let id = req.id.unwrap_or(Value::Null);

    match req.method.as_str() {
        "initialize" => {
            let result = json!({
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {
                    "tools": {
                        "listChanged": false
                    }
                },
                "serverInfo": {
                    "name": SERVER_NAME,
                    "version": SERVER_VERSION
                }
            });
            json_rpc_response(StatusCode::OK, &session_id, JsonRpcResponse::ok(id, result))
        }
        "notifications/initialized" | "ping" => json_rpc_response(
            StatusCode::OK,
            &session_id,
            JsonRpcResponse::ok(id, json!({})),
        ),
        "tools/list" => {
            let result = json!({ "tools": tool_definitions() });
            json_rpc_response(StatusCode::OK, &session_id, JsonRpcResponse::ok(id, result))
        }
        "tools/call" => {
            let Some(tool_name) = req.params.get("name").and_then(|v| v.as_str()) else {
                return json_rpc_response(
                    StatusCode::OK,
                    &session_id,
                    JsonRpcResponse::err(id, -32602, "Missing params.name for tools/call", None),
                );
            };
            let arguments = req
                .params
                .get("arguments")
                .cloned()
                .unwrap_or_else(|| json!({}));

            let start = Instant::now();
            let dispatch = dispatch_tool(&state, tool_name, arguments);
            let elapsed = start.elapsed().as_secs_f64();
            histogram!("mcp_tool_duration_seconds", "tool" => tool_name.to_string())
                .record(elapsed);

            match dispatch {
                Ok(value) => {
                    counter!("mcp_tool_calls_total", "tool" => tool_name.to_string(), "status" => "ok")
                        .increment(1);
                    let text = serde_json::to_string_pretty(&value).unwrap_or_else(|_| "{}".into());
                    let tool_result = json!({
                        "content": [
                            {
                                "type": "text",
                                "text": text
                            }
                        ],
                        "structuredContent": value,
                        "isError": false
                    });
                    json_rpc_response(
                        StatusCode::OK,
                        &session_id,
                        JsonRpcResponse::ok(id, tool_result),
                    )
                }
                Err(ToolDispatchError::UnknownTool(name)) => {
                    counter!("mcp_tool_calls_total", "tool" => name.clone(), "status" => "unknown")
                        .increment(1);
                    json_rpc_response(
                        StatusCode::OK,
                        &session_id,
                        JsonRpcResponse::err(id, -32602, format!("Unknown tool: {}", name), None),
                    )
                }
                Err(ToolDispatchError::InvalidArguments(msg)) => {
                    counter!("mcp_tool_calls_total", "tool" => tool_name.to_string(), "status" => "invalid_args")
                        .increment(1);
                    json_rpc_response(
                        StatusCode::OK,
                        &session_id,
                        JsonRpcResponse::err(id, -32602, msg, None),
                    )
                }
                Err(ToolDispatchError::ExecutionError(msg)) => {
                    warn!(tool = %tool_name, error = %msg, "MCP tool execution failed");
                    counter!("mcp_tool_calls_total", "tool" => tool_name.to_string(), "status" => "error")
                        .increment(1);
                    let tool_result = json!({
                        "content": [
                            {
                                "type": "text",
                                "text": msg
                            }
                        ],
                        "isError": true
                    });
                    json_rpc_response(
                        StatusCode::OK,
                        &session_id,
                        JsonRpcResponse::ok(id, tool_result),
                    )
                }
            }
        }
        other => json_rpc_response(
            StatusCode::OK,
            &session_id,
            JsonRpcResponse::err(id, -32601, format!("Method not found: {}", other), None),
        ),
    }
}

fn json_rpc_response(status: StatusCode, session_id: &str, payload: JsonRpcResponse) -> Response {
    let mut res = (status, Json(payload)).into_response();
    if let Ok(val) = HeaderValue::from_str(session_id) {
        res.headers_mut().insert("mcp-session-id", val);
    }
    res
}

enum ToolDispatchError {
    UnknownTool(String),
    InvalidArguments(String),
    ExecutionError(String),
}

fn dispatch_tool(
    state: &AppState,
    tool_name: &str,
    arguments: Value,
) -> std::result::Result<Value, ToolDispatchError> {
    match tool_name {
        "prepare_workspace" => {
            let mut req: PrepareWorkspaceRequest = serde_json::from_value(arguments)
                .map_err(|e| ToolDispatchError::InvalidArguments(e.to_string()))?;
            if req.workspaces_root.is_none() {
                req.workspaces_root = state.workspaces_root.clone();
            }
            if req.demo_env_root.is_none() {
                req.demo_env_root = state.demo_env_root.clone();
            }
            let out = prepare_workspace(&req)
                .map_err(|e| ToolDispatchError::ExecutionError(e.to_string()))?;
            serde_json::to_value(out).map_err(|e| ToolDispatchError::ExecutionError(e.to_string()))
        }
        "scan_patterns" => {
            let req: ScanPatternsRequest = serde_json::from_value(arguments)
                .map_err(|e| ToolDispatchError::InvalidArguments(e.to_string()))?;
            let out = scan_patterns(&req)
                .map_err(|e| ToolDispatchError::ExecutionError(e.to_string()))?;
            counter!("ast_scan_hits_total", "ruleset" => req.ruleset_id.clone())
                .increment(out.total_hits as u64);
            serde_json::to_value(out).map_err(|e| ToolDispatchError::ExecutionError(e.to_string()))
        }
        "extract_dependency_graph" => {
            let req: ExtractGraphRequest = serde_json::from_value(arguments)
                .map_err(|e| ToolDispatchError::InvalidArguments(e.to_string()))?;
            let out = extract_dependency_graph(&req)
                .map_err(|e| ToolDispatchError::ExecutionError(e.to_string()))?;
            serde_json::to_value(out).map_err(|e| ToolDispatchError::ExecutionError(e.to_string()))
        }
        "compute_migration_waves" => {
            let req: ComputeWavesRequest = serde_json::from_value(arguments)
                .map_err(|e| ToolDispatchError::InvalidArguments(e.to_string()))?;
            let out = compute_migration_waves(&req)
                .map_err(|e| ToolDispatchError::ExecutionError(e.to_string()))?;
            serde_json::to_value(out).map_err(|e| ToolDispatchError::ExecutionError(e.to_string()))
        }
        "verify_wave_diff" => {
            let req: VerifyWaveDiffRequest = serde_json::from_value(arguments)
                .map_err(|e| ToolDispatchError::InvalidArguments(e.to_string()))?;
            let out = verify_wave_diff(&req)
                .map_err(|e| ToolDispatchError::ExecutionError(e.to_string()))?;
            serde_json::to_value(out).map_err(|e| ToolDispatchError::ExecutionError(e.to_string()))
        }
        "apply_wave_diff" => {
            let req: ApplyWaveDiffRequest = serde_json::from_value(arguments)
                .map_err(|e| ToolDispatchError::InvalidArguments(e.to_string()))?;
            let out = apply_wave_diff(&req)
                .map_err(|e| ToolDispatchError::ExecutionError(e.to_string()))?;
            serde_json::to_value(out).map_err(|e| ToolDispatchError::ExecutionError(e.to_string()))
        }
        "commit_wave" => {
            let req: CommitWaveRequest = serde_json::from_value(arguments)
                .map_err(|e| ToolDispatchError::InvalidArguments(e.to_string()))?;
            let out = commit_wave_request(&req)
                .map_err(|e| ToolDispatchError::ExecutionError(e.to_string()))?;
            serde_json::to_value(out).map_err(|e| ToolDispatchError::ExecutionError(e.to_string()))
        }
        other => Err(ToolDispatchError::UnknownTool(other.to_string())),
    }
}

pub fn tool_definitions() -> Value {
    json!([
        {
            "name": "prepare_workspace",
            "description": "Attaches a local repo or demo scenario, or clones a remote git_url into an isolated local workspace and creates a local migration branch (never pushes).",
            "inputSchema": {
                "type": "object",
                "required": ["source", "migration_id"],
                "properties": {
                    "migration_id": { "type": "string" },
                    "workspaces_root": { "type": "string" },
                    "demo_env_root": { "type": "string" },
                    "source": {
                        "type": "object",
                        "required": ["source_type"],
                        "properties": {
                            "source_type": { "type": "string", "enum": ["demo_scenario", "local_path", "git_url"] },
                            "scenario_id": { "type": "string" },
                            "local_path": { "type": "string" },
                            "git_url": { "type": "string" },
                            "base_ref": { "type": "string", "default": "HEAD" }
                        }
                    }
                }
            }
        },
        {
            "name": "scan_patterns",
            "description": "Runs polyglot tree-sitter AST deprecation & anti-pattern scans across Python, HTML, CSS, JS, TS, and TSX.",
            "inputSchema": {
                "type": "object",
                "required": ["root_path"],
                "properties": {
                    "root_path": { "type": "string" },
                    "ruleset_id": { "type": "string", "default": "all" },
                    "languages": {
                        "type": "array",
                        "items": { "type": "string", "enum": ["python", "html", "css", "js", "ts", "tsx"] }
                    },
                    "path_glob": { "type": "string" }
                }
            }
        },
        {
            "name": "extract_dependency_graph",
            "description": "Extracts typed Python (Module/Symbol/DeprecatedAPI) or Web (Page/Stylesheet/Script/DOMBinding/Component/Route) dependency nodes and edges for FalkorDB.",
            "inputSchema": {
                "type": "object",
                "required": ["track", "root_path"],
                "properties": {
                    "track": { "type": "string", "enum": ["in_place_upgrade", "framework_modernization", "custom"] },
                    "root_path": { "type": "string" },
                    "ruleset_id": { "type": "string" }
                }
            }
        },
        {
            "name": "compute_migration_waves",
            "description": "Computes Tarjan SCC-condensed leaf-first Kahn topological waves (Track A) or 4-wave + optional Cutover frontend modernization plans (Track B).",
            "inputSchema": {
                "type": "object",
                "required": ["track", "root_path"],
                "properties": {
                    "track": { "type": "string", "enum": ["in_place_upgrade", "framework_modernization", "custom"] },
                    "root_path": { "type": "string" },
                    "max_files_per_wave": { "type": "integer", "minimum": 1, "default": 4 },
                    "ruleset_id": { "type": "string" },
                    "blueprint": { "type": "object" }
                }
            }
        },
        {
            "name": "verify_wave_diff",
            "description": "Anti-cheat wave diff verifier: enforces wave file scope, blocks test deletions, rejects new # type: ignore / # noqa / @ts-ignore / @ts-expect-error / eslint-disable suppressions, blocks raw DOM leaks in React/Next.js files, and verifies zero remaining target AST violations.",
            "inputSchema": {
                "type": "object",
                "required": ["wave_files", "git_diff", "track"],
                "properties": {
                    "wave_files": { "type": "array", "items": { "type": "string" } },
                    "target_dir": { "type": "string" },
                    "git_diff": { "type": "string" },
                    "ruleset_id": { "type": "string", "default": "all" },
                    "track": { "type": "string", "enum": ["in_place_upgrade", "framework_modernization", "custom"] },
                    "workspace_path": { "type": "string" }
                }
            }
        },
        {
            "name": "apply_wave_diff",
            "description": "Applies a unified git diff onto workspace_path on disk (or reverts working tree to HEAD when revert=true).",
            "inputSchema": {
                "type": "object",
                "required": ["workspace_path"],
                "properties": {
                    "workspace_path": { "type": "string" },
                    "git_diff": { "type": "string", "default": "" },
                    "revert": { "type": "boolean", "default": false }
                }
            }
        },
        {
            "name": "commit_wave",
            "description": "Stages wave files and creates a local commit on the isolated migration branch (NEVER pushes to remote origins).",
            "inputSchema": {
                "type": "object",
                "required": ["workspace_path", "wave_index"],
                "properties": {
                    "workspace_path": { "type": "string" },
                    "wave_index": { "type": "integer", "minimum": 1 },
                    "message": { "type": "string", "default": "" },
                    "files": { "type": "array", "items": { "type": "string" } }
                }
            }
        }
    ])
}
