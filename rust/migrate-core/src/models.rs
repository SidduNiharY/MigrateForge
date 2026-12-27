use serde::{Deserialize, Serialize};
use std::collections::BTreeMap;
use std::path::Path;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, PartialOrd, Ord, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Language {
    Python,
    Html,
    Css,
    Js,
    Ts,
    Tsx,
}

impl Language {
    pub fn from_extension(ext: &str) -> Option<Self> {
        match ext.to_ascii_lowercase().as_str() {
            "py" | "pyi" => Some(Self::Python),
            "html" | "htm" => Some(Self::Html),
            "css" => Some(Self::Css),
            "js" | "mjs" | "cjs" | "jsx" => Some(Self::Js),
            "ts" | "mts" | "cts" => Some(Self::Ts),
            "tsx" => Some(Self::Tsx),
            _ => None,
        }
    }

    pub fn from_path(path: &Path) -> Option<Self> {
        path.extension()
            .and_then(|e| e.to_str())
            .and_then(Self::from_extension)
    }

    pub fn as_str(&self) -> &'static str {
        match self {
            Self::Python => "python",
            Self::Html => "html",
            Self::Css => "css",
            Self::Js => "js",
            Self::Ts => "ts",
            Self::Tsx => "tsx",
        }
    }

    pub fn is_web(&self) -> bool {
        !matches!(self, Self::Python)
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Track {
    InPlaceUpgrade,
    FrameworkModernization,
    Custom,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum WaveKind {
    InPlace,
    Scaffold,
    LogicState,
    Components,
    PagesRoutes,
    Cutover,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum SourceType {
    DemoScenario,
    LocalPath,
    GitUrl,
}

fn default_base_ref() -> String {
    "HEAD".to_string()
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TargetRepoSource {
    pub source_type: SourceType,
    #[serde(default)]
    pub scenario_id: Option<String>,
    #[serde(default)]
    pub local_path: Option<String>,
    #[serde(default)]
    pub git_url: Option<String>,
    #[serde(default = "default_base_ref")]
    pub base_ref: String,
}

fn default_framework() -> String {
    "react_vite".to_string()
}

fn default_language() -> String {
    "ts".to_string()
}

fn default_styling() -> String {
    "tailwind".to_string()
}

fn default_state_lib() -> String {
    "context".to_string()
}

fn default_output_dir() -> String {
    "modernized".to_string()
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FrontendTargetOptions {
    #[serde(default = "default_framework")]
    pub framework: String,
    #[serde(default = "default_language")]
    pub language: String,
    #[serde(default = "default_styling")]
    pub styling: String,
    #[serde(default = "default_state_lib")]
    pub state_lib: String,
    #[serde(default = "default_output_dir")]
    pub output_dir: String,
    #[serde(default)]
    pub include_cutover_wave: bool,
}

impl Default for FrontendTargetOptions {
    fn default() -> Self {
        Self {
            framework: default_framework(),
            language: default_language(),
            styling: default_styling(),
            state_lib: default_state_lib(),
            output_dir: default_output_dir(),
            include_cutover_wave: false,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MigrationBlueprintConfig {
    pub track: Track,
    #[serde(default)]
    pub preset_id: Option<String>,
    #[serde(default)]
    pub frontend_options: Option<FrontendTargetOptions>,
    #[serde(default)]
    pub custom_instructions: Option<String>,
    #[serde(default)]
    pub uploaded_doc_ids: Vec<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct DeprecationHit {
    pub file_path: String,
    pub language: Language,
    pub symbol_fqn: String,
    pub line_start: usize,
    pub line_end: usize,
    pub rule_id: String,
    pub matched_snippet: String,
    pub replacement_hint: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct SharedHtmlFragment {
    pub fragment_id: String,
    pub tag: String,
    pub component_name: String,
    pub occurrence_count: usize,
    pub files: Vec<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct DependencyWave {
    pub wave_index: usize,
    pub wave_kind: WaveKind,
    pub files: Vec<String>,
    pub depends_on_waves: Vec<usize>,
    pub scc_groups: Vec<Vec<String>>,
    pub deprecation_hits: Vec<DeprecationHit>,
    #[serde(default)]
    pub description: String,
    #[serde(default)]
    pub domain_id: Option<String>,
    #[serde(default)]
    pub parallel_group: Option<u32>,
    #[serde(default)]
    pub is_milestone: bool,
    #[serde(default)]
    pub scoped_routes: Vec<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct GraphNode {
    pub id: String,
    pub label: String,
    pub properties: BTreeMap<String, serde_json::Value>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct GraphEdge {
    pub source: String,
    pub target: String,
    pub relation: String,
    pub properties: BTreeMap<String, serde_json::Value>,
}

#[derive(Debug, Clone, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct DependencyGraph {
    pub track: String,
    pub root_path: String,
    pub nodes: Vec<GraphNode>,
    pub edges: Vec<GraphEdge>,
    pub files_scanned: usize,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PrepareWorkspaceRequest {
    pub source: TargetRepoSource,
    pub migration_id: String,
    #[serde(default)]
    pub workspaces_root: Option<String>,
    #[serde(default)]
    pub demo_env_root: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PrepareWorkspaceResult {
    pub migration_id: String,
    pub workspace_path: String,
    pub branch_name: String,
    pub base_commit: String,
    pub source_type: SourceType,
    pub remote_push_disabled: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ScanPatternsRequest {
    pub root_path: String,
    #[serde(default = "default_ruleset")]
    pub ruleset_id: String,
    #[serde(default)]
    pub languages: Vec<Language>,
    #[serde(default)]
    pub path_glob: Option<String>,
}

fn default_ruleset() -> String {
    "all".to_string()
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ScanPatternsResult {
    pub ruleset_id: String,
    pub root_path: String,
    pub files_scanned: usize,
    pub total_hits: usize,
    pub hits: Vec<DeprecationHit>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ExtractGraphRequest {
    pub track: Track,
    pub root_path: String,
    #[serde(default)]
    pub ruleset_id: Option<String>,
}

fn default_max_files() -> usize {
    4
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ComputeWavesRequest {
    pub track: Track,
    pub root_path: String,
    #[serde(default)]
    pub blueprint: Option<MigrationBlueprintConfig>,
    #[serde(default = "default_max_files")]
    pub max_files_per_wave: usize,
    #[serde(default)]
    pub ruleset_id: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ComputeWavesResult {
    pub track: Track,
    pub total_waves: usize,
    pub total_files: usize,
    pub total_hits: usize,
    pub scc_cycle_count: usize,
    pub waves: Vec<DependencyWave>,
    pub graph_summary: GraphSummary,
    #[serde(default)]
    pub detected_vendor_libs: Vec<String>,
    #[serde(default)]
    pub vendor_npm_mappings: BTreeMap<String, String>,
    #[serde(default)]
    pub skipped_vendor_files: usize,
    #[serde(default)]
    pub shared_fragments: Vec<SharedHtmlFragment>,
}

pub type WavePlanResult = ComputeWavesResult;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ApplyWaveDiffRequest {
    pub workspace_path: String,
    #[serde(default)]
    pub git_diff: String,
    #[serde(default)]
    pub revert: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ApplyWaveDiffResult {
    pub applied: bool,
    pub reverted: bool,
    pub workspace_path: String,
    pub files_touched: Vec<String>,
    pub message: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CommitWaveRequest {
    pub workspace_path: String,
    pub wave_index: usize,
    #[serde(default)]
    pub message: String,
    #[serde(default)]
    pub files: Vec<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CommitWaveResult {
    pub committed: bool,
    pub commit_sha: String,
    pub wave_index: usize,
    pub branch_name: String,
    pub remote_push_disabled: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct GraphSummary {
    pub node_count: usize,
    pub edge_count: usize,
    pub files_scanned: usize,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct VerifyWaveDiffRequest {
    pub wave_files: Vec<String>,
    #[serde(default)]
    pub target_dir: Option<String>,
    pub git_diff: String,
    #[serde(default = "default_ruleset")]
    pub ruleset_id: String,
    pub track: Track,
    #[serde(default)]
    pub workspace_path: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SuppressionViolation {
    pub file_path: String,
    pub line_number: usize,
    pub pattern: String,
    pub line_content: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct VerifyWaveDiffResult {
    pub passed: bool,
    pub remaining_ast_violations: usize,
    pub remaining_hits: Vec<DeprecationHit>,
    pub out_of_scope_files: Vec<String>,
    pub deleted_test_files: Vec<String>,
    pub deleted_test_functions: Vec<String>,
    pub new_suppressions: Vec<SuppressionViolation>,
    pub raw_dom_leaks: Vec<DeprecationHit>,
    pub no_new_suppressions: bool,
    pub errors: Vec<String>,
}
