use anyhow::{Context, Result};
use clap::{Args, Parser, Subcommand, ValueEnum};
use migrate_core::{
    compute_migration_waves, ComputeWavesRequest, FrontendTargetOptions, MigrationBlueprintConfig,
    Track,
};
use serde_json::{json, Value};

#[derive(Debug, Parser)]
#[command(
    name = "migrateforge",
    version,
    about = "MigrateForge CLI — Autonomous Multi-Track Codebase Migration Studio"
)]
struct Cli {
    /// MigrateForge FastAPI backend URL
    #[arg(
        long,
        global = true,
        env = "MIGRATEFORGE_BACKEND_URL",
        default_value = "http://localhost:8000"
    )]
    backend_url: String,

    /// Emit raw JSON output
    #[arg(long, global = true)]
    json: bool,

    /// Tenant identifier header for backend requests
    #[arg(long, global = true, default_value = "demo-tenant")]
    tenant_id: String,

    /// Data clearance level (public | internal | restricted)
    #[arg(long, global = true, default_value = "internal")]
    clearance: String,

    #[command(subcommand)]
    command: Commands,
}

#[derive(Debug, Clone, Copy, ValueEnum)]
enum TrackArg {
    #[value(name = "in_place_upgrade")]
    InPlaceUpgrade,
    #[value(name = "framework_modernization")]
    FrameworkModernization,
    #[value(name = "custom")]
    Custom,
}

impl From<TrackArg> for Track {
    fn from(value: TrackArg) -> Self {
        match value {
            TrackArg::InPlaceUpgrade => Track::InPlaceUpgrade,
            TrackArg::FrameworkModernization => Track::FrameworkModernization,
            TrackArg::Custom => Track::Custom,
        }
    }
}

impl TrackArg {
    fn as_str(&self) -> &'static str {
        match self {
            Self::InPlaceUpgrade => "in_place_upgrade",
            Self::FrameworkModernization => "framework_modernization",
            Self::Custom => "custom",
        }
    }
}

#[derive(Debug, Args, Clone)]
struct MigrationFlags {
    /// Target repository source: demo scenario id, local path, or git URL
    #[arg(long)]
    source: Option<String>,

    /// Migration track
    #[arg(long, value_enum, default_value_t = TrackArg::InPlaceUpgrade)]
    track: TrackArg,

    /// Preset blueprint ID (e.g. pydantic-v1-to-v2, html-to-react-vite, html-to-nextjs-app)
    #[arg(long)]
    preset: Option<String>,

    /// Target frontend framework (react_vite | nextjs_app | nextjs_pages)
    #[arg(long, default_value = "react_vite")]
    target_framework: String,

    /// Target frontend language (ts | js)
    #[arg(long, default_value = "ts")]
    language: String,

    /// Target styling system (tailwind | css_modules | raw_css)
    #[arg(long, default_value = "tailwind")]
    styling: String,

    /// Target state library (context | zustand)
    #[arg(long, default_value = "context")]
    state_lib: String,

    /// Fast LLM provider/model spec (e.g. ollama:qwen2.5:7b or anthropic:claude-3-5-haiku-latest)
    #[arg(long, default_value = "ollama:qwen2.5:7b")]
    fast_provider: String,

    /// Coding LLM provider/model spec (e.g. ollama:qwen2.5-coder:14b or anthropic:claude-sonnet-4-20250514)
    #[arg(long, default_value = "ollama:qwen2.5-coder:14b")]
    coding_provider: String,

    /// Optional maximum run budget in USD
    #[arg(long)]
    max_budget: Option<f64>,

    /// Include optional final Cutover wave for Track B modernization
    #[arg(long, default_value_t = false)]
    cutover: bool,

    /// Maximum files per migration wave
    #[arg(long, default_value_t = 4)]
    max_files_per_wave: usize,
}

#[derive(Debug, Subcommand)]
enum Commands {
    /// Scan repository and compute or submit a multi-wave migration plan
    Plan {
        #[command(flatten)]
        flags: MigrationFlags,

        /// Run wave planner locally using migrate-core without contacting the backend API
        #[arg(long, default_value_t = false)]
        local: bool,
    },
    /// Approve, revise, or reject an active migration wave
    RunWave {
        /// Migration run ID
        #[arg(long)]
        migration_id: String,

        /// 1-based wave index
        #[arg(long, default_value_t = 1)]
        wave: usize,

        /// HITL decision action (approve | revise | reject)
        #[arg(long, default_value = "approve")]
        action: String,

        /// Optional reviewer notes for revision/rejection
        #[arg(long)]
        notes: Option<String>,

        /// Optional Idempotency-Key (auto-generated if omitted)
        #[arg(long)]
        idempotency_key: Option<String>,

        #[command(flatten)]
        flags: MigrationFlags,
    },
    /// Inspect seeded evaluation scenarios or trigger an eval run summary
    Eval {
        /// Optional scenario ID filter (e.g. scenario/01-pydantic-v1-to-v2)
        #[arg(long)]
        scenario: Option<String>,

        /// Number of pass@k / pass^k trials
        #[arg(long, default_value_t = 3)]
        k: usize,

        #[command(flatten)]
        flags: MigrationFlags,
    },
    /// Check migration run status (all runs or a specific migration ID)
    Status {
        /// Optional migration run ID
        #[arg(long)]
        migration_id: Option<String>,
    },
    /// List configured LLM providers, availability, and models from backend
    Providers,
}

fn split_provider_model(spec: &str) -> (String, String) {
    if let Some((provider, model)) = spec.split_once(':') {
        (provider.to_string(), model.to_string())
    } else {
        let default_model = match spec {
            "anthropic" => "claude-sonnet-4-20250514",
            "openai" => "gpt-4o",
            _ => "qwen2.5:7b",
        };
        (spec.to_string(), default_model.to_string())
    }
}

fn build_target_source(source: &str) -> Value {
    if source.starts_with("http://") || source.starts_with("https://") || source.starts_with("git@")
    {
        json!({
            "source_type": "git_url",
            "git_url": source,
            "base_ref": "HEAD"
        })
    } else if source.starts_with("scenario/") {
        json!({
            "source_type": "demo_scenario",
            "scenario_id": source,
            "base_ref": source
        })
    } else {
        json!({
            "source_type": "local_path",
            "local_path": source,
            "base_ref": "HEAD"
        })
    }
}

fn build_migration_payload(flags: &MigrationFlags) -> Value {
    let source_str = flags
        .source
        .as_deref()
        .unwrap_or("scenario/01-pydantic-v1-to-v2");
    let (fast_provider, fast_model) = split_provider_model(&flags.fast_provider);
    let (coding_provider, coding_model) = split_provider_model(&flags.coding_provider);

    let frontend_options = if matches!(flags.track, TrackArg::FrameworkModernization) {
        Some(json!({
            "framework": flags.target_framework,
            "language": flags.language,
            "styling": flags.styling,
            "state_lib": flags.state_lib,
            "output_dir": "modernized",
            "include_cutover_wave": flags.cutover
        }))
    } else {
        None
    };

    json!({
        "target": build_target_source(source_str),
        "blueprint": {
            "track": flags.track.as_str(),
            "preset_id": flags.preset,
            "frontend_options": frontend_options,
            "custom_instructions": null,
            "uploaded_doc_ids": []
        },
        "routing": {
            "fast_provider": fast_provider,
            "fast_model": fast_model,
            "coding_provider": coding_provider,
            "coding_model": coding_model,
            "max_run_budget_usd": flags.max_budget,
            "allow_cloud_override_on_restricted": false
        },
        "max_files_per_wave": flags.max_files_per_wave,
        "strict_typecheck": true
    })
}

#[tokio::main]
async fn main() -> Result<()> {
    let cli = Cli::parse();
    let client = reqwest::Client::builder()
        .user_agent(format!("migrateforge-cli/{}", env!("CARGO_PKG_VERSION")))
        .build()?;
    let base = cli.backend_url.trim_end_matches('/');

    match cli.command {
        Commands::Plan { flags, local } => {
            if local {
                let root = flags
                    .source
                    .clone()
                    .context("--source <local_path> is required when using --local")?;
                let track: Track = flags.track.into();
                let blueprint = MigrationBlueprintConfig {
                    track,
                    preset_id: flags.preset.clone(),
                    frontend_options: if track == Track::FrameworkModernization {
                        Some(FrontendTargetOptions {
                            framework: flags.target_framework.clone(),
                            language: flags.language.clone(),
                            styling: flags.styling.clone(),
                            state_lib: flags.state_lib.clone(),
                            output_dir: "modernized".to_string(),
                            include_cutover_wave: flags.cutover,
                        })
                    } else {
                        None
                    },
                    custom_instructions: None,
                    uploaded_doc_ids: Vec::new(),
                };
                let result = compute_migration_waves(&ComputeWavesRequest {
                    track,
                    root_path: root,
                    blueprint: Some(blueprint),
                    max_files_per_wave: flags.max_files_per_wave,
                    ruleset_id: flags.preset.clone(),
                })?;

                if cli.json {
                    println!("{}", serde_json::to_string_pretty(&result)?);
                } else {
                    println!(
                        "MigrateForge Local Wave Plan | track={:?} | waves={} | files={} | hits={} | scc_cycles={}",
                        result.track,
                        result.total_waves,
                        result.total_files,
                        result.total_hits,
                        result.scc_cycle_count
                    );
                    for w in &result.waves {
                        println!(
                            "  Wave {} [{:?}] deps={:?} files={} hits={} -> {}",
                            w.wave_index,
                            w.wave_kind,
                            w.depends_on_waves,
                            w.files.len(),
                            w.deprecation_hits.len(),
                            w.files.join(", ")
                        );
                    }
                }
            } else {
                let payload = build_migration_payload(&flags);
                let resp = client
                    .post(format!("{}/api/migrations", base))
                    .header("X-Tenant-Id", &cli.tenant_id)
                    .header("X-Clearance", &cli.clearance)
                    .json(&payload)
                    .send()
                    .await
                    .with_context(|| format!("failed to contact backend at {}", base))?;
                let status = resp.status();
                let body: Value = resp.json().await.unwrap_or_else(|_| json!({}));
                if !status.is_success() {
                    anyhow::bail!("backend returned {}: {}", status, body);
                }
                println!("{}", serde_json::to_string_pretty(&body)?);
            }
        }
        Commands::RunWave {
            migration_id,
            wave,
            action,
            notes,
            idempotency_key,
            ..
        } => {
            let key = idempotency_key
                .unwrap_or_else(|| format!("{}-wave-{}-{}", migration_id, wave, action));
            let payload = json!({
                "action": action,
                "reviewer_notes": notes
            });
            let resp = client
                .post(format!(
                    "{}/api/migrations/{}/waves/{}/decision",
                    base, migration_id, wave
                ))
                .header("X-Tenant-Id", &cli.tenant_id)
                .header("X-Clearance", &cli.clearance)
                .header("Idempotency-Key", key)
                .json(&payload)
                .send()
                .await
                .with_context(|| format!("failed to contact backend at {}", base))?;
            let status = resp.status();
            let body: Value = resp.json().await.unwrap_or_else(|_| json!({}));
            if !status.is_success() {
                anyhow::bail!("backend returned {}: {}", status, body);
            }
            println!("{}", serde_json::to_string_pretty(&body)?);
        }
        Commands::Eval { scenario, k, flags } => {
            let resp = client
                .get(format!("{}/api/scenarios", base))
                .header("X-Tenant-Id", &cli.tenant_id)
                .header("X-Clearance", &cli.clearance)
                .send()
                .await
                .with_context(|| format!("failed to contact backend at {}", base))?;
            let status = resp.status();
            let body: Value = resp.json().await.unwrap_or_else(|_| json!({}));
            if !status.is_success() {
                anyhow::bail!("backend returned {}: {}", status, body);
            }
            let summary = json!({
                "k": k,
                "scenario_filter": scenario,
                "fast_provider": flags.fast_provider,
                "coding_provider": flags.coding_provider,
                "max_budget": flags.max_budget,
                "cutover": flags.cutover,
                "scenarios": body
            });
            println!("{}", serde_json::to_string_pretty(&summary)?);
        }
        Commands::Status { migration_id } => {
            let url = match migration_id {
                Some(id) => format!("{}/api/migrations/{}", base, id),
                None => format!("{}/api/migrations", base),
            };
            let resp = client
                .get(&url)
                .header("X-Tenant-Id", &cli.tenant_id)
                .header("X-Clearance", &cli.clearance)
                .send()
                .await
                .with_context(|| format!("failed to contact backend at {}", url))?;
            let status = resp.status();
            let body: Value = resp.json().await.unwrap_or_else(|_| json!({}));
            if !status.is_success() {
                anyhow::bail!("backend returned {}: {}", status, body);
            }
            println!("{}", serde_json::to_string_pretty(&body)?);
        }
        Commands::Providers => {
            let url = format!("{}/api/providers", base);
            let resp = client
                .get(&url)
                .header("X-Tenant-Id", &cli.tenant_id)
                .header("X-Clearance", &cli.clearance)
                .send()
                .await
                .with_context(|| format!("failed to contact backend at {}", url))?;
            let status = resp.status();
            let body: Value = resp.json().await.unwrap_or_else(|_| json!({}));
            if !status.is_success() {
                anyhow::bail!("backend returned {}: {}", status, body);
            }
            println!("{}", serde_json::to_string_pretty(&body)?);
        }
    }

    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn cli_parses_all_required_subcommands_and_flags() {
        let parsed = Cli::try_parse_from([
            "migrateforge",
            "--backend-url",
            "http://127.0.0.1:8000",
            "plan",
            "--source",
            "demo_env/target_repo_web",
            "--track",
            "framework_modernization",
            "--preset",
            "html-to-react-vite",
            "--target-framework",
            "react_vite",
            "--language",
            "ts",
            "--styling",
            "tailwind",
            "--state-lib",
            "zustand",
            "--fast-provider",
            "ollama:qwen2.5:7b",
            "--coding-provider",
            "anthropic:claude-sonnet-4-20250514",
            "--max-budget",
            "2.5",
            "--cutover",
        ])
        .expect("plan command should parse");

        assert_eq!(parsed.backend_url, "http://127.0.0.1:8000");
        match parsed.command {
            Commands::Plan { flags, local } => {
                assert!(!local);
                assert_eq!(flags.source.as_deref(), Some("demo_env/target_repo_web"));
                assert_eq!(flags.preset.as_deref(), Some("html-to-react-vite"));
                assert_eq!(flags.target_framework, "react_vite");
                assert_eq!(flags.language, "ts");
                assert_eq!(flags.styling, "tailwind");
                assert_eq!(flags.state_lib, "zustand");
                assert_eq!(flags.max_budget, Some(2.5));
                assert!(flags.cutover);
            }
            _ => panic!("expected Plan command"),
        }

        assert!(Cli::try_parse_from([
            "migrateforge",
            "run-wave",
            "--migration-id",
            "mig-1",
            "--wave",
            "2",
            "--action",
            "approve"
        ])
        .is_ok());

        assert!(Cli::try_parse_from([
            "migrateforge",
            "eval",
            "--scenario",
            "scenario/01-pydantic-v1-to-v2",
            "--k",
            "3"
        ])
        .is_ok());

        assert!(Cli::try_parse_from(["migrateforge", "status", "--migration-id", "mig-1"]).is_ok());
        assert!(Cli::try_parse_from(["migrateforge", "providers"]).is_ok());
    }

    #[test]
    fn payload_builder_emits_expected_schema() {
        let parsed = Cli::try_parse_from([
            "migrateforge",
            "plan",
            "--source",
            "https://github.com/example/repo.git",
            "--track",
            "framework_modernization",
            "--target-framework",
            "nextjs_app",
            "--language",
            "ts",
            "--styling",
            "css_modules",
            "--state-lib",
            "context",
            "--cutover",
        ])
        .unwrap();

        if let Commands::Plan { flags, .. } = parsed.command {
            let payload = build_migration_payload(&flags);
            assert_eq!(payload["target"]["source_type"], "git_url");
            assert_eq!(payload["blueprint"]["track"], "framework_modernization");
            assert_eq!(
                payload["blueprint"]["frontend_options"]["framework"],
                "nextjs_app"
            );
            assert_eq!(
                payload["blueprint"]["frontend_options"]["include_cutover_wave"],
                true
            );
        }
    }
}
