use anyhow::Result;
use metrics_exporter_prometheus::PrometheusBuilder;
use migrate_repo_mcp::{build_router, AppState};
use std::net::SocketAddr;
use std::sync::Arc;
use tracing::info;
use tracing_subscriber::EnvFilter;

#[tokio::main]
async fn main() -> Result<()> {
    tracing_subscriber::fmt()
        .with_env_filter(
            EnvFilter::try_from_default_env()
                .unwrap_or_else(|_| EnvFilter::new("info,migrate_repo_mcp=info,migrate_core=info")),
        )
        .json()
        .init();

    let prometheus = PrometheusBuilder::new().install_recorder()?;

    let state = Arc::new(AppState {
        prometheus: Some(prometheus),
        workspaces_root: std::env::var("MIGRATEFORGE_WORKSPACES_DIR").ok(),
        demo_env_root: std::env::var("MIGRATEFORGE_DEMO_ENV_DIR").ok(),
    });

    let bind_addr: SocketAddr = std::env::var("MCP_BIND_ADDR")
        .or_else(|_| std::env::var("BIND_ADDR"))
        .or_else(|_| std::env::var("PORT").map(|p| format!("0.0.0.0:{}", p)))
        .unwrap_or_else(|_| "0.0.0.0:8081".to_string())
        .parse()?;

    let app = build_router(state);
    let listener = tokio::net::TcpListener::bind(bind_addr).await?;
    info!(%bind_addr, "migrate-repo-mcp Streamable HTTP server listening");

    axum::serve(listener, app)
        .with_graceful_shutdown(shutdown_signal())
        .await?;

    Ok(())
}

async fn shutdown_signal() {
    let ctrl_c = async {
        let _ = tokio::signal::ctrl_c().await;
    };

    #[cfg(unix)]
    let terminate = async {
        if let Ok(mut sig) =
            tokio::signal::unix::signal(tokio::signal::unix::SignalKind::terminate())
        {
            sig.recv().await;
        }
    };

    #[cfg(not(unix))]
    let terminate = std::future::pending::<()>();

    tokio::select! {
        _ = ctrl_c => {},
        _ = terminate => {},
    }
    info!("shutdown signal received, draining migrate-repo-mcp");
}
