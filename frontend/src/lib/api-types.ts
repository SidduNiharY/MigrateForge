/**
 * Core TypeScript API contracts for MigrateForge War-Room Studio.
 * Aligned with DESIGN.md Section 5 and FastAPI Pydantic V2 schemas.
 * Note: Raw provider credentials are strictly server-managed and never
 * appear in frontend types or state.
 */

export type ProviderId = "ollama" | "anthropic" | "openai" | "openai_compatible";

export type ClearanceLevel = "public" | "internal" | "restricted";

export type TargetSourceType = "demo_scenario" | "local_path" | "git_url";

export type MigrationTrack = "in_place_upgrade" | "framework_modernization" | "custom";

export type FrontendFramework = "react_vite" | "nextjs_app" | "nextjs_pages";
export type FrontendLanguage = "ts" | "js";
export type FrontendStyling = "tailwind" | "css_modules" | "raw_css";
export type FrontendStateLib = "context" | "zustand";

export type CodeLanguage = "python" | "html" | "css" | "js" | "ts" | "tsx";

export type WaveKind =
  | "in_place"
  | "scaffold"
  | "logic_state"
  | "components"
  | "pages_routes"
  | "cutover";

export type WaveStatus =
  | "pending"
  | "migrating"
  | "verified"
  | "awaiting_hitl"
  | "degraded"
  | "rejected";

export type ApprovalAction = "approve" | "revise" | "reject";

export type HitlMode = "per_wave" | "per_milestone";

export interface SharedHtmlFragment {
  fragment_id: string;
  tag: string;
  occurrence_count: number;
  files: string[];
}

export interface ProviderModelInfo {
  id: string;
  label: string;
  tier: "fast" | "coding" | "both";
  input_cost_per_1m_usd: number;
  output_cost_per_1m_usd: number;
  context_window: number;
  supports_prompt_caching: boolean;
}

export interface ProviderAvailability {
  provider: ProviderId;
  display_name: string;
  available: boolean;
  is_local: boolean;
  status_note: string;
  default_fast_model: string;
  default_coding_model: string;
  models: ProviderModelInfo[];
}

export interface ProviderRoutingConfig {
  fast_provider: ProviderId;
  fast_model: string;
  coding_provider: ProviderId;
  coding_model: string;
  max_run_budget_usd: number | null;
  allow_cloud_override_on_restricted: boolean;
}

export interface TargetRepoSource {
  source_type: TargetSourceType;
  scenario_id: string | null;
  local_path: string | null;
  git_url: string | null;
  base_ref: string;
}

export interface FrontendTargetOptions {
  framework: FrontendFramework;
  language: FrontendLanguage;
  styling: FrontendStyling;
  state_lib: FrontendStateLib;
  output_dir: string;
  include_cutover_wave: boolean;
  strangler_fig_proxy?: boolean;
}

export interface MigrationBlueprintConfig {
  track: MigrationTrack;
  preset_id: string | null;
  frontend_options: FrontendTargetOptions | null;
  custom_instructions: string | null;
  uploaded_doc_ids: string[];
  hitl_mode?: HitlMode;
  enable_parallel_domains?: boolean;
  max_parallel_domains?: number;
}

export interface MigrationSpec {
  migration_id?: string;
  target: TargetRepoSource;
  blueprint: MigrationBlueprintConfig;
  routing: ProviderRoutingConfig;
  max_files_per_wave: number;
  strict_typecheck: boolean;
}

export interface DeprecationHit {
  id?: string;
  file_path: string;
  language: CodeLanguage;
  symbol_fqn: string;
  line_start: number;
  line_end: number;
  rule_id: string;
  matched_snippet: string;
  replacement_hint: string;
  wave_index?: number;
}

export interface ScreenshotComparison {
  route: string;
  viewport: "desktop" | "mobile";
  legacy_url: string;
  migrated_url: string;
  visual_diff_score: number; // 0.0 to 1.0 (e.g., 0.018 = 1.8% delta)
  advisory_status: "pass" | "review" | "warn";
  playwright_passed: boolean;
  console_errors: number;
  hydration_errors?: number;
}

export interface WaveVerificationResult {
  wave_index: number;
  track: MigrationTrack;
  baseline_checked: boolean;
  remaining_ast_violations: number;
  static_checks_passed: boolean;
  static_checks_summary?: string;
  tests_passed: boolean;
  tests_summary?: string;
  zero_console_errors: boolean | null;
  no_new_suppressions: boolean;
  screenshot_pairs: ScreenshotComparison[];
  wave_cost_usd: number;
  git_diff: string;
  degraded_mode: boolean;
}

export interface DependencyWave {
  wave_index: number;
  title: string;
  wave_kind: WaveKind;
  status: WaveStatus;
  files: string[];
  depends_on_waves: number[];
  scc_groups: string[][];
  deprecation_hits: DeprecationHit[];
  domain_id?: string | null;
  parallel_group?: number | null;
  is_milestone?: boolean;
  scoped_routes?: string[];
  verification?: WaveVerificationResult | null;
  reviewer_notes?: string | null;
  commit_sha?: string | null;
}

export interface WaveApprovalDecision {
  action: ApprovalAction;
  reviewer_notes: string | null;
}

export interface WaveDecisionResponse {
  migration_id: string;
  wave_index: number;
  action: ApprovalAction;
  wave_status: WaveStatus;
  next_wave_index: number | null;
  idempotency_key: string;
  message: string;
}

export interface ScenarioDescriptor {
  id: string;
  code: string;
  title: string;
  description: string;
  track: MigrationTrack;
  category: "track_a_python" | "track_b_web";
  preset_id: string;
  repo_path: string;
  branch: string;
  languages: CodeLanguage[];
  expected_waves: number;
  recommended_clearance: ClearanceLevel;
  default_frontend_options?: FrontendTargetOptions;
  security_scenario?: boolean;
}

export interface UploadedDocResponse {
  doc_id: string;
  filename: string;
  chunks_indexed: number;
  clearance: ClearanceLevel;
}

export interface PersonaContext {
  tenant_id: string;
  clearance: ClearanceLevel;
}

export interface MigrationRunDetail {
  migration_id: string;
  title: string;
  status:
    | "initializing"
    | "running"
    | "awaiting_hitl"
    | "completed"
    | "aborted"
    | "degraded";
  spec: MigrationSpec;
  persona: PersonaContext;
  effective_routing: ProviderRoutingConfig;
  restricted_fallback_applied: boolean;
  created_at: string;
  total_cost_usd: number;
  total_ast_hits_initial: number;
  total_ast_hits_remaining: number;
  detected_vendor_libs?: string[];
  shared_fragments?: SharedHtmlFragment[];
  waves: DependencyWave[];
  active_wave_index: number;
}
