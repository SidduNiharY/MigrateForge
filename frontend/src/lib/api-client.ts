import { parseAguiEventJson, type AguiEvent } from "./agui-events";
import type { components } from "./api-schema";
import type {
  CodeLanguage,
  DependencyWave,
  MigrationRunDetail,
  MigrationSpec,
  PersonaContext,
  ProviderAvailability,
  ProviderModelInfo,
  ScenarioDescriptor,
  ScreenshotComparison,
  UploadedDocResponse,
  WaveApprovalDecision,
  WaveDecisionResponse,
  WaveStatus,
  WaveVerificationResult,
} from "./api-types";
import { generateIdempotencyKey } from "./utils";

type BackendProvidersResponse = components["schemas"]["ProvidersResponse"];
type BackendProviderAvailability = components["schemas"]["ProviderAvailability"];
type BackendScenariosResponse = components["schemas"]["ScenariosResponse"];
type BackendScenarioSummary = components["schemas"]["ScenarioSummary"];
type BackendMigrationListResponse =
  components["schemas"]["MigrationListResponse"];
type BackendMigrationRunResponse = components["schemas"]["MigrationRunResponse"];
type BackendCustomDocUploadResponse =
  components["schemas"]["CustomDocUploadResponse"];
type BackendWaveDecisionResponse = components["schemas"]["WaveDecisionResponse"];
type BackendScreenshotComparison = components["schemas"]["ScreenshotComparison"];
type BackendWaveVerification = components["schemas"]["WaveVerificationResult"];

const DEFAULT_API_BASE = (
  process.env.NEXT_PUBLIC_API_BASE_URL ??
  process.env.NEXT_PUBLIC_API_URL ??
  "http://localhost:8000"
).replace(/\/$/, "");

export function getApiBaseUrl(): string {
  return DEFAULT_API_BASE;
}

function buildPersonaHeaders(persona?: PersonaContext): Record<string, string> {
  if (!persona) return {};
  return {
    "X-Tenant-Id": persona.tenant_id,
    "X-Clearance": persona.clearance,
    "X-MigrateForge-Tenant": persona.tenant_id,
    "X-MigrateForge-Clearance": persona.clearance,
  };
}

async function fetchJson<T>(
  path: string,
  init?: RequestInit & { timeoutMs?: number },
): Promise<T> {
  const controller = new AbortController();
  const timeoutId = setTimeout(
    () => controller.abort(),
    init?.timeoutMs ?? 8000,
  );
  try {
    const res = await fetch(`${DEFAULT_API_BASE}${path}`, {
      ...init,
      signal: controller.signal,
      headers: {
        Accept: "application/json",
        ...(init?.headers ?? {}),
      },
    });
    if (!res.ok) {
      const detail = await res.text().catch(() => res.statusText);
      throw new Error(`API ${res.status}: ${detail}`);
    }
    return (await res.json()) as T;
  } finally {
    clearTimeout(timeoutId);
  }
}

export function mapBackendProvider(
  p: BackendProviderAvailability,
): ProviderAvailability {
  const pricing = p.pricing_per_1m_tokens ?? {};
  const modelIds =
    p.models && p.models.length > 0
      ? p.models
      : Array.from(new Set([p.default_fast_model, p.default_coding_model]));

  const models: ProviderModelInfo[] = modelIds.map((id) => {
    const price = pricing[id];
    const isFast = id === p.default_fast_model;
    const isCoding = id === p.default_coding_model;
    return {
      id,
      label: id,
      tier: isFast && isCoding ? "both" : isFast ? "fast" : "coding",
      input_cost_per_1m_usd: price?.input_per_1m_usd ?? 0,
      output_cost_per_1m_usd: price?.output_per_1m_usd ?? 0,
      context_window: p.is_local ? 32768 : 128000,
      supports_prompt_caching: p.prompt_caching_mode !== "prefix_reuse",
    };
  });

  return {
    provider: p.provider,
    display_name: p.display_name,
    available: p.configured,
    is_local: p.is_local,
    status_note: p.notes || (p.configured ? "Configured on server" : "Unavailable"),
    default_fast_model: p.default_fast_model,
    default_coding_model: p.default_coding_model,
    models,
  };
}

export function mapBackendScenario(
  s: BackendScenarioSummary,
): ScenarioDescriptor {
  const isWeb = s.track === "framework_modernization";
  const languages: CodeLanguage[] = isWeb
    ? ["html", "css", "js", "ts", "tsx"]
    : ["python"];
  return {
    id: s.scenario_id,
    code: String(s.number).padStart(2, "0"),
    title: s.title,
    description: s.description,
    track: s.track,
    category: isWeb ? "track_b_web" : "track_a_python",
    preset_id: s.preset_id,
    repo_path: s.repo_root,
    branch: s.branch,
    languages,
    expected_waves: s.expected_waves,
    recommended_clearance: s.default_clearance,
    default_frontend_options: s.frontend_options ?? undefined,
    security_scenario: s.default_clearance === "restricted",
  };
}

function normalizeWaveStatus(
  status: components["schemas"]["DependencyWave"]["status"],
): WaveStatus {
  if (status === "approved") return "verified";
  if (status === "revised") return "migrating";
  return status;
}

function mapScreenshotPair(
  pair: BackendScreenshotComparison,
  testsPassed: boolean,
  zeroConsoleErrors: boolean | null | undefined,
): ScreenshotComparison {
  return {
    route: pair.route,
    viewport: pair.viewport,
    legacy_url: pair.legacy_image_url,
    migrated_url: pair.migrated_image_url,
    visual_diff_score: pair.visual_diff_score,
    advisory_status:
      pair.visual_diff_score <= 0.05
        ? "pass"
        : pair.visual_diff_score <= 0.15
          ? "review"
          : "warn",
    playwright_passed: testsPassed,
    console_errors: zeroConsoleErrors === false ? 1 : 0,
    hydration_errors: 0,
  };
}

function mapVerification(v: BackendWaveVerification): WaveVerificationResult {
  return {
    wave_index: v.wave_index,
    track: v.track,
    baseline_checked: v.baseline_checked,
    remaining_ast_violations: v.remaining_ast_violations,
    static_checks_passed: v.static_checks_passed,
    tests_passed: v.tests_passed,
    zero_console_errors: v.zero_console_errors ?? null,
    no_new_suppressions: v.no_new_suppressions,
    screenshot_pairs: (v.screenshot_pairs ?? []).map((p) =>
      mapScreenshotPair(p, v.tests_passed, v.zero_console_errors),
    ),
    wave_cost_usd: v.wave_cost_usd,
    git_diff: v.git_diff,
    degraded_mode: v.degraded_mode,
  };
}

export function mapBackendMigrationRun(
  run: BackendMigrationRunResponse,
): MigrationRunDetail {
  const verificationsByWave = new Map<number, WaveVerificationResult>();
  for (const v of run.verifications ?? []) {
    verificationsByWave.set(v.wave_index, mapVerification(v));
  }

  const waves: DependencyWave[] = (run.waves ?? []).map((w) => ({
    wave_index: w.wave_index,
    title: w.title || `Wave ${w.wave_index} (${w.wave_kind})`,
    wave_kind: w.wave_kind,
    status: normalizeWaveStatus(w.status),
    files: w.files ?? [],
    depends_on_waves: w.depends_on_waves ?? [],
    scc_groups: w.scc_groups ?? [],
    domain_id: w.domain_id ?? null,
    parallel_group: w.parallel_group ?? null,
    is_milestone: w.is_milestone ?? false,
    scoped_routes: w.scoped_routes ?? [],
    deprecation_hits: (w.deprecation_hits ?? []).map((h, idx) => ({
      id: `${run.migration_id}-w${w.wave_index}-${idx}`,
      ...h,
      wave_index: w.wave_index,
    })),
    verification: verificationsByWave.get(w.wave_index) ?? null,
  }));

  const initialHits = waves.reduce(
    (sum, w) => sum + w.deprecation_hits.length,
    0,
  );
  const remainingHits = waves.reduce((sum, w) => {
    if (w.verification) return sum + w.verification.remaining_ast_violations;
    return sum + w.deprecation_hits.length;
  }, 0);

  const normalizedStatus: MigrationRunDetail["status"] =
    run.status === "queued" || run.status === "planning"
      ? "initializing"
      : run.status === "failed"
        ? "degraded"
        : run.status;

  const specRouting = run.spec.routing ?? {
    fast_provider: run.effective_providers.fast_provider,
    fast_model: run.effective_providers.fast_model,
    coding_provider: run.effective_providers.coding_provider,
    coding_model: run.effective_providers.coding_model,
    max_run_budget_usd: null,
    allow_cloud_override_on_restricted: false,
  };

  return {
    migration_id: run.migration_id,
    title:
      run.spec.target.scenario_id ??
      run.spec.blueprint.preset_id ??
      run.migration_id,
    status: normalizedStatus,
    spec: {
      migration_id: run.spec.migration_id,
      target: {
        source_type: run.spec.target.source_type,
        scenario_id: run.spec.target.scenario_id ?? null,
        local_path: run.spec.target.local_path ?? null,
        git_url: run.spec.target.git_url ?? null,
        base_ref: run.spec.target.base_ref,
      },
      blueprint: {
        track: run.spec.blueprint.track,
        preset_id: run.spec.blueprint.preset_id,
        frontend_options: run.spec.blueprint.frontend_options ?? null,
        custom_instructions: run.spec.blueprint.custom_instructions ?? null,
        uploaded_doc_ids: run.spec.blueprint.uploaded_doc_ids ?? [],
        hitl_mode: run.spec.blueprint.hitl_mode,
        enable_parallel_domains: run.spec.blueprint.enable_parallel_domains,
        max_parallel_domains: run.spec.blueprint.max_parallel_domains,
      },
      routing: specRouting,
      max_files_per_wave: run.spec.max_files_per_wave,
      strict_typecheck: run.spec.strict_typecheck,
    },
    persona: {
      tenant_id: run.tenant_id,
      clearance: run.clearance,
    },
    effective_routing: {
      ...specRouting,
      fast_provider: run.effective_providers.fast_provider,
      fast_model: run.effective_providers.fast_model,
      coding_provider: run.effective_providers.coding_provider,
      coding_model: run.effective_providers.coding_model,
    },
    restricted_fallback_applied: run.effective_providers.fallback_applied,
    created_at: run.created_at ?? new Date().toISOString(),
    total_cost_usd: run.total_cost_usd,
    total_ast_hits_initial: initialHits,
    total_ast_hits_remaining: remainingHits,
    detected_vendor_libs: run.detected_vendor_libs ?? [],
    shared_fragments: (run.shared_fragments ?? []).map((f) => ({
      fragment_id: f.fragment_id,
      tag: f.tag,
      occurrence_count: f.occurrence_count,
      files: f.files ?? [],
    })),
    waves,
    active_wave_index: run.current_wave_index ?? waves[0]?.wave_index ?? 1,
  };
}

export async function fetchProviders(): Promise<ProviderAvailability[]> {
  const data = await fetchJson<BackendProvidersResponse>("/api/providers", {
    timeoutMs: 4000,
  });
  return data.providers.map(mapBackendProvider);
}

export async function fetchScenarios(): Promise<ScenarioDescriptor[]> {
  const data = await fetchJson<BackendScenariosResponse>("/api/scenarios", {
    timeoutMs: 4000,
  });
  return data.scenarios.map(mapBackendScenario);
}

export async function fetchMigrations(
  persona: PersonaContext,
): Promise<MigrationRunDetail[]> {
  const data = await fetchJson<BackendMigrationListResponse>(
    "/api/migrations",
    {
      headers: buildPersonaHeaders(persona),
      timeoutMs: 4000,
    },
  );
  const items = data.items ?? data.migrations ?? [];
  return items.map(mapBackendMigrationRun);
}

export async function fetchMigrationById(
  migrationId: string,
  persona: PersonaContext,
): Promise<MigrationRunDetail> {
  const data = await fetchJson<BackendMigrationRunResponse>(
    `/api/migrations/${encodeURIComponent(migrationId)}`,
    {
      headers: buildPersonaHeaders(persona),
      timeoutMs: 5000,
    },
  );
  return mapBackendMigrationRun(data);
}

export async function createMigrationRun(
  spec: MigrationSpec,
  persona: PersonaContext,
): Promise<MigrationRunDetail> {
  const data = await fetchJson<BackendMigrationRunResponse>("/api/migrations", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...buildPersonaHeaders(persona),
    },
    body: JSON.stringify(spec),
    timeoutMs: 12000,
  });
  return mapBackendMigrationRun(data);
}

export async function uploadCustomMigrationDoc(
  file: File,
  persona: PersonaContext,
): Promise<UploadedDocResponse> {
  const form = new FormData();
  form.append("file", file);
  form.append("title", file.name);
  form.append("clearance", persona.clearance);
  const data = await fetchJson<BackendCustomDocUploadResponse>(
    "/api/docs/upload",
    {
      method: "POST",
      headers: buildPersonaHeaders(persona),
      body: form,
      timeoutMs: 15000,
    },
  );
  return {
    doc_id: data.doc_id,
    filename: data.title,
    chunks_indexed: data.chunks_indexed,
    clearance: data.clearance,
  };
}

export async function submitWaveDecision(
  migrationId: string,
  waveIndex: number,
  decision: WaveApprovalDecision,
  persona: PersonaContext,
  idempotencyKey?: string,
): Promise<WaveDecisionResponse> {
  const key =
    idempotencyKey ??
    generateIdempotencyKey(migrationId, waveIndex, decision.action);
  const data = await fetchJson<BackendWaveDecisionResponse>(
    `/api/migrations/${encodeURIComponent(migrationId)}/waves/${waveIndex}/decision`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Idempotency-Key": key,
        ...buildPersonaHeaders(persona),
      },
      body: JSON.stringify(decision),
      timeoutMs: 10000,
    },
  );

  const mappedRun = mapBackendMigrationRun(data.run);
  const wave = mappedRun.waves.find((w) => w.wave_index === waveIndex);
  return {
    migration_id: data.migration_id,
    wave_index: data.wave_index,
    action: data.action,
    wave_status: wave?.status ?? "verified",
    next_wave_index: mappedRun.active_wave_index,
    idempotency_key: key,
    message: data.idempotent_replay
      ? "Idempotent replay acknowledged"
      : `Wave ${waveIndex} ${data.action} applied`,
  };
}

export function resolveArtifactUrl(
  migrationId: string,
  artifactPath: string,
): string {
  if (
    artifactPath.startsWith("data:") ||
    artifactPath.startsWith("http://") ||
    artifactPath.startsWith("https://")
  ) {
    return artifactPath;
  }
  if (artifactPath.startsWith("/api/")) {
    return `${DEFAULT_API_BASE}${artifactPath}`;
  }
  if (artifactPath.startsWith("/")) {
    return artifactPath;
  }
  return `${DEFAULT_API_BASE}/api/migrations/${encodeURIComponent(migrationId)}/artifacts/${artifactPath}`;
}

export interface StreamHandlers {
  onEvent: (event: AguiEvent) => void;
  onOpen?: () => void;
  onError?: (err: Event) => void;
}

export function subscribeMigrationStream(
  migrationId: string,
  handlers: StreamHandlers,
): () => void {
  if (typeof EventSource === "undefined") {
    return () => {};
  }
  const url = `${DEFAULT_API_BASE}/api/migrations/${encodeURIComponent(migrationId)}/stream`;
  const source = new EventSource(url);

  source.onopen = () => {
    handlers.onOpen?.();
  };

  source.onmessage = (msg) => {
    const parsed = parseAguiEventJson(msg.data);
    if (parsed) {
      handlers.onEvent(parsed);
    }
  };

  const eventNames = [
    "RUN_STARTED",
    "STEP_STARTED",
    "STEP_FINISHED",
    "TOOL_CALL_START",
    "TOOL_CALL_RESULT",
    "STATE_DELTA",
    "COST_UPDATE",
    "HITL_INTERRUPT",
    "RUN_FINISHED",
    "RUN_ERROR",
  ];

  for (const name of eventNames) {
    source.addEventListener(name, (evt) => {
      const messageEvt = evt as MessageEvent<string>;
      const parsed = parseAguiEventJson(messageEvt.data);
      if (parsed) {
        handlers.onEvent(parsed);
      }
    });
  }

  source.onerror = (err) => {
    handlers.onError?.(err);
  };

  return () => {
    source.close();
  };
}
