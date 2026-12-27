"""Core Pydantic V2 contracts for MigrateForge migrations, waves, and HITL gates."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.schemas.providers import ProviderName, ProviderRoutingConfig

MigrationTrack = Literal["in_place_upgrade", "framework_modernization", "custom"]
SourceType = Literal["demo_scenario", "local_path", "git_url"]
LanguageKind = Literal["python", "html", "css", "js", "ts", "tsx"]
WaveKind = Literal[
    "in_place",
    "scaffold",
    "logic_state",
    "components",
    "pages_routes",
    "cutover",
]
WaveStatus = Literal[
    "pending",
    "migrating",
    "verified",
    "awaiting_hitl",
    "approved",
    "revised",
    "rejected",
    "degraded",
]
MigrationStatus = Literal[
    "queued",
    "planning",
    "running",
    "awaiting_hitl",
    "completed",
    "aborted",
    "failed",
]
ClearanceName = Literal["public", "internal", "restricted"]


class TargetRepoSource(BaseModel):
    """Flexible target repository selector (Bundled Demo, Local Path, or Git URL)."""

    source_type: SourceType = "demo_scenario"
    scenario_id: str | None = Field(
        default=None,
        description="Demo scenario identifier, e.g. scenario/01-pydantic-v1-to-v2.",
    )
    local_path: str | None = Field(
        default=None,
        description="Local filesystem directory or Git repository path.",
    )
    git_url: str | None = Field(
        default=None,
        description="Remote Git clone URL (cloned locally only; never auto-pushed).",
    )
    base_ref: str = Field(default="HEAD", description="Git branch, tag, or commit ref.")

    @model_validator(mode="after")
    def validate_source_target(self) -> TargetRepoSource:
        if self.source_type == "demo_scenario" and not self.scenario_id:
            raise ValueError("scenario_id is required when source_type='demo_scenario'")
        if self.source_type == "local_path" and not self.local_path:
            raise ValueError("local_path is required when source_type='local_path'")
        if self.source_type == "git_url" and not self.git_url:
            raise ValueError("git_url is required when source_type='git_url'")
        return self


class FrontendTargetOptions(BaseModel):
    """Toggleable architecture options for Track B Frontend Modernization."""

    framework: Literal["react_vite", "nextjs_app", "nextjs_pages"] = "react_vite"
    language: Literal["ts", "js"] = "ts"
    styling: Literal["tailwind", "css_modules", "raw_css"] = "tailwind"
    state_lib: Literal["context", "zustand"] = "context"
    output_dir: str = Field(
        default="modernized",
        min_length=1,
        description="Side-by-side target directory created alongside legacy files.",
    )
    include_cutover_wave: bool = Field(
        default=False,
        description="When True, appends a final Cutover wave promoting output_dir.",
    )
    strangler_fig_proxy: bool = Field(
        default=False,
        description="When True, generates Next.js rewrites or Vite proxy routing unmatched legacy paths during incremental rollout.",
    )


class MigrationBlueprintConfig(BaseModel):
    """Track, preset, frontend options, scale controls, and custom instructions for a migration."""

    track: MigrationTrack = "in_place_upgrade"
    preset_id: str | None = Field(
        default="pydantic-v1-to-v2",
        description="Preset ruleset/blueprint id (e.g. pydantic-v1-to-v2, html-to-react-vite).",
    )
    frontend_options: FrontendTargetOptions | None = None
    custom_instructions: str | None = None
    uploaded_doc_ids: list[str] = Field(default_factory=list)
    hitl_mode: Literal["per_wave", "per_milestone"] = Field(
        default="per_wave",
        description="Pause for HITL approval on every wave or only on milestone/cutover waves.",
    )
    enable_parallel_domains: bool = Field(
        default=False,
        description="Execute independent domain sub-waves sharing a parallel_group concurrently.",
    )
    max_parallel_domains: int = Field(
        default=3,
        ge=1,
        le=8,
        description="Maximum concurrent domain sub-waves when enable_parallel_domains is True.",
    )

    @model_validator(mode="after")
    def ensure_frontend_options(self) -> MigrationBlueprintConfig:
        if self.track == "framework_modernization" and self.frontend_options is None:
            self.frontend_options = FrontendTargetOptions()
        return self


class MigrationSpec(BaseModel):
    """Complete specification for a multi-wave migration run."""

    migration_id: str
    target: TargetRepoSource
    blueprint: MigrationBlueprintConfig
    routing: ProviderRoutingConfig = Field(default_factory=ProviderRoutingConfig)
    max_files_per_wave: int = Field(default=5, ge=1, le=50)
    strict_typecheck: bool = True


class MigrationCreateRequest(BaseModel):
    """Request payload for POST /api/migrations."""

    migration_id: str | None = Field(
        default=None,
        description="Optional client-supplied id; auto-generated if omitted.",
    )
    target: TargetRepoSource
    blueprint: MigrationBlueprintConfig
    routing: ProviderRoutingConfig = Field(default_factory=ProviderRoutingConfig)
    max_files_per_wave: int = Field(default=5, ge=1, le=50)
    strict_typecheck: bool = True


class DeprecationHit(BaseModel):
    """Exact AST location of a deprecated Python construct or legacy Web/DOM anti-pattern."""

    file_path: str
    language: LanguageKind
    symbol_fqn: str
    line_start: int = Field(ge=1)
    line_end: int = Field(ge=1)
    rule_id: str
    matched_snippet: str
    replacement_hint: str


class SharedHtmlFragment(BaseModel):
    """Repeated structural HTML fragment deduplicated across pages for Wave 3 component reuse."""

    fragment_id: str
    tag: str
    occurrence_count: int = Field(ge=2)
    files: list[str] = Field(default_factory=list)


class DependencyWave(BaseModel):
    """Single SCC-condensed or domain-sharded topological wave in the migration DAG."""

    wave_index: int = Field(ge=1)
    wave_kind: WaveKind
    title: str = ""
    status: WaveStatus = "pending"
    files: list[str] = Field(default_factory=list)
    depends_on_waves: list[int] = Field(default_factory=list)
    scc_groups: list[list[str]] = Field(default_factory=list)
    deprecation_hits: list[DeprecationHit] = Field(default_factory=list)
    domain_id: str | None = Field(
        default=None,
        description="Feature-domain identifier for large-repo sub-wave sharding (e.g. checkout, catalog).",
    )
    parallel_group: int | None = Field(
        default=None,
        description="Parallel execution lane id shared by independent sub-waves.",
    )
    is_milestone: bool = Field(
        default=False,
        description="True when this wave closes a major stage/domain milestone (used in per_milestone HITL mode).",
    )
    scoped_routes: list[str] = Field(
        default_factory=list,
        description="Subset of web routes verified by Playwright during non-milestone Track B sub-waves.",
    )


class ScreenshotComparison(BaseModel):
    """Advisory desktop/mobile visual comparison for Track B Frontend Modernization waves."""

    viewport: Literal["desktop", "mobile"]
    route: str
    legacy_image_url: str
    migrated_image_url: str
    visual_diff_score: float = Field(
        ge=0.0,
        le=1.0,
        description="Normalized advisory visual diff score (0.0 = identical, 1.0 = distinct).",
    )
    advisory_notes: str | None = None


class WaveVerificationResult(BaseModel):
    """Deterministic mechanical verification result produced inside the offline sandbox."""

    wave_index: int = Field(ge=1)
    track: MigrationTrack
    baseline_checked: bool
    remaining_ast_violations: int = Field(ge=0)
    static_checks_passed: bool
    tests_passed: bool
    zero_console_errors: bool | None = None
    no_new_suppressions: bool = True
    screenshot_pairs: list[ScreenshotComparison] = Field(default_factory=list)
    wave_cost_usd: float = Field(default=0.0, ge=0.0)
    git_diff: str = ""
    degraded_mode: bool = False
    failure_reasons: list[str] = Field(default_factory=list)
    attempt_count: int = Field(default=1, ge=1)


class WaveApprovalDecision(BaseModel):
    """Engineer HITL decision submitted for an awaiting wave."""

    action: Literal["approve", "revise", "reject"]
    reviewer_notes: str | None = None


class EffectiveProviderInfo(BaseModel):
    """Effective resolved providers after clearance & privacy policy evaluation."""

    fast_provider: ProviderName
    fast_model: str
    coding_provider: ProviderName
    coding_model: str
    fallback_applied: bool = False
    fallback_reason: str | None = None


class CostEntrySummary(BaseModel):
    """Per-wave or per-call USD cost record."""

    wave_index: int | None = None
    provider: ProviderName
    model: str
    tier: Literal["fast", "coding"]
    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0
    cost_usd: float = 0.0
    fallback_applied: bool = False


class MigrationRunResponse(BaseModel):
    """Full state snapshot of a migration run for War-Room UI and CLI polling."""

    migration_id: str
    tenant_id: str
    clearance: ClearanceName
    status: MigrationStatus
    spec: MigrationSpec
    effective_providers: EffectiveProviderInfo
    waves: list[DependencyWave] = Field(default_factory=list)
    current_wave_index: int | None = None
    verifications: list[WaveVerificationResult] = Field(default_factory=list)
    total_cost_usd: float = 0.0
    cost_entries: list[CostEntrySummary] = Field(default_factory=list)
    approved_waves: list[int] = Field(default_factory=list)
    detected_vendor_libs: list[str] = Field(default_factory=list)
    shared_fragments: list[SharedHtmlFragment] = Field(default_factory=list)
    pii_redactions_count: int = 0
    prompt_injections_flagged: int = 0
    summary: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class MigrationListResponse(BaseModel):
    """List of migration runs visible to the current tenant & clearance."""

    items: list[MigrationRunResponse]
    migrations: list[MigrationRunResponse] = Field(default_factory=list)
    total: int


class WaveDecisionResponse(BaseModel):
    """Response returned after applying a HITL approve/revise/reject decision."""

    migration_id: str
    wave_index: int
    action: Literal["approve", "revise", "reject"]
    run: MigrationRunResponse
    idempotent_replay: bool = False


class ScenarioSummary(BaseModel):
    """Metadata for one of the 10 seeded demo scenarios."""

    scenario_id: str
    number: int = Field(ge=1, le=10)
    title: str
    description: str
    track: MigrationTrack
    preset_id: str
    repo_root: str
    branch: str
    default_clearance: ClearanceName = "internal"
    expected_waves: int = Field(ge=1)
    frontend_options: FrontendTargetOptions | None = None
    tags: list[str] = Field(default_factory=list)


class ScenariosResponse(BaseModel):
    """Response payload for GET /api/scenarios."""

    scenarios: list[ScenarioSummary]


class CustomDocUploadRequest(BaseModel):
    """JSON body alternative for POST /api/docs/upload."""

    title: str = Field(min_length=1)
    content: str = Field(min_length=1)
    track: MigrationTrack = "custom"
    framework: str = "custom"
    clearance: ClearanceName = "internal"


class CustomDocUploadResponse(BaseModel):
    """Result of uploading and indexing a custom migration guide."""

    doc_id: str
    title: str
    chunks_indexed: int
    clearance: ClearanceName
    tenant_id: str
    embeddings_dimensions: int = 768
