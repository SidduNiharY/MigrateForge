import { create } from "zustand";
import type { AguiEvent } from "@/lib/agui-events";
import {
  createMigrationRun,
  fetchMigrations,
  fetchProviders,
  fetchScenarios,
  submitWaveDecision,
} from "@/lib/api-client";
import type {
  ApprovalAction,
  ClearanceLevel,
  DependencyWave,
  MigrationRunDetail,
  MigrationSpec,
  PersonaContext,
  ProviderAvailability,
  ProviderRoutingConfig,
  ScenarioDescriptor,
  WaveStatus,
} from "@/lib/api-types";
import {
  DEFAULT_PROVIDERS,
  DEMO_EVENTS_BY_RUN,
  DEMO_SCENARIOS,
  INITIAL_DEMO_RUNS,
} from "@/lib/demo-data";
import { generateIdempotencyKey } from "@/lib/utils";

export type InspectorTab = "diff" | "screenshots" | "hits" | "metrics";

export type StreamConnectionMode = "live" | "demo" | "connecting";

export interface EffectiveRoutingResolution {
  effective: ProviderRoutingConfig;
  restrictedFallbackApplied: boolean;
  blockedProviders: string[];
}

export function resolveEffectiveRouting(
  routing: ProviderRoutingConfig,
  clearance: ClearanceLevel,
): EffectiveRoutingResolution {
  if (clearance !== "restricted" || routing.allow_cloud_override_on_restricted) {
    return {
      effective: routing,
      restrictedFallbackApplied: false,
      blockedProviders: [],
    };
  }

  const blocked: string[] = [];
  let fastProvider = routing.fast_provider;
  let fastModel = routing.fast_model;
  let codingProvider = routing.coding_provider;
  let codingModel = routing.coding_model;

  if (fastProvider !== "ollama") {
    blocked.push(fastProvider);
    fastProvider = "ollama";
    fastModel = "qwen2.5:7b";
  }
  if (codingProvider !== "ollama") {
    if (!blocked.includes(codingProvider)) {
      blocked.push(codingProvider);
    }
    codingProvider = "ollama";
    codingModel = "qwen2.5-coder:14b";
  }

  return {
    effective: {
      ...routing,
      fast_provider: fastProvider,
      fast_model: fastModel,
      coding_provider: codingProvider,
      coding_model: codingModel,
    },
    restrictedFallbackApplied: blocked.length > 0,
    blockedProviders: blocked,
  };
}

interface WarRoomState {
  providers: ProviderAvailability[];
  scenarios: ScenarioDescriptor[];
  backendOnline: boolean;
  bootstrapped: boolean;

  runs: MigrationRunDetail[];
  activeRunId: string;
  selectedWaveIndex: number;
  activeInspectorTab: InspectorTab;

  eventsByRun: Record<string, AguiEvent[]>;
  streamMode: StreamConnectionMode;

  persona: PersonaContext;
  routing: ProviderRoutingConfig;

  wizardOpen: boolean;
  commandPaletteOpen: boolean;
  submittingDecision: boolean;
  lastIdempotencyKey: string | null;

  bootstrap: () => Promise<void>;
  selectRun: (migrationId: string) => void;
  selectWave: (waveIndex: number) => void;
  setInspectorTab: (tab: InspectorTab) => void;
  setPersona: (persona: Partial<PersonaContext>) => void;
  updateRouting: (patch: Partial<ProviderRoutingConfig>) => void;
  setWizardOpen: (open: boolean) => void;
  setCommandPaletteOpen: (open: boolean) => void;
  setStreamMode: (mode: StreamConnectionMode) => void;
  appendEvent: (runId: string, event: AguiEvent) => void;
  launchMigration: (spec: MigrationSpec) => Promise<{
    run: MigrationRunDetail;
    mode: "live" | "demo";
  }>;
  decideWave: (
    waveIndex: number,
    action: ApprovalAction,
    reviewerNotes: string | null,
  ) => Promise<{ idempotencyKey: string; mode: "live" | "demo" }>;
}

function buildSimulatedRun(
  spec: MigrationSpec,
  persona: PersonaContext,
  scenarios: ScenarioDescriptor[],
): MigrationRunDetail {
  const migrationId =
    spec.migration_id ??
    `run-${spec.blueprint.track === "framework_modernization" ? "web" : "py"}-${Math.random().toString(36).slice(2, 7)}`;

  const scenario = spec.target.scenario_id
    ? scenarios.find((s) => s.id === spec.target.scenario_id)
    : undefined;

  const resolved = resolveEffectiveRouting(spec.routing, persona.clearance);
  const isTrackB = spec.blueprint.track === "framework_modernization";
  const fw = spec.blueprint.frontend_options?.framework ?? "react_vite";
  const outDir = spec.blueprint.frontend_options?.output_dir || "modernized";
  const includeCutover = Boolean(
    spec.blueprint.frontend_options?.include_cutover_wave,
  );

  const title = scenario
    ? `Scenario ${scenario.code} · ${scenario.title}`
    : spec.target.source_type === "git_url"
      ? `Git Repo · ${spec.target.git_url?.split("/").pop() ?? "remote"}`
      : `Local Repo · ${spec.target.local_path?.split("/").pop() ?? "workspace"}`;

  const waves: DependencyWave[] = isTrackB
    ? [
        {
          wave_index: 1,
          title: `Scaffold (${fw})`,
          wave_kind: "scaffold",
          status: "verified",
          files: [`${outDir}/package.json`, `${outDir}/src/index.css`],
          depends_on_waves: [],
          scc_groups: [],
          deprecation_hits: [],
          verification: {
            wave_index: 1,
            track: "framework_modernization",
            baseline_checked: true,
            remaining_ast_violations: 0,
            static_checks_passed: true,
            static_checks_summary: "tsc --noEmit · eslint · build PASS",
            tests_passed: true,
            tests_summary: "Legacy Playwright baseline captured",
            zero_console_errors: true,
            no_new_suppressions: true,
            screenshot_pairs: [],
            wave_cost_usd:
              resolved.effective.coding_provider === "ollama" ? 0 : 0.05,
            git_diff: `--- a/index.html\n+++ b/${outDir}/package.json\n@@ -1,2 +1,6 @@\n-<!-- legacy static bundle -->\n+{\n+  "name": "modernized-app",\n+  "framework": "${fw}"\n+}`,
            degraded_mode: false,
          },
        },
        {
          wave_index: 2,
          title: `Shared Logic & State (${spec.blueprint.frontend_options?.state_lib ?? "context"})`,
          wave_kind: "logic_state",
          status: "awaiting_hitl",
          files: [`${outDir}/src/state/store.ts`],
          depends_on_waves: [1],
          scc_groups: [],
          deprecation_hits: [
            {
              id: `${migrationId}-h1`,
              file_path: "app.js",
              language: "js",
              symbol_fqn: "document.getElementById",
              line_start: 14,
              line_end: 16,
              rule_id: "web-raw-dom-mutation",
              matched_snippet: `document.getElementById("root").innerHTML = render();`,
              replacement_hint: "Move state transitions into typed React state store",
              wave_index: 2,
            },
          ],
          verification: {
            wave_index: 2,
            track: "framework_modernization",
            baseline_checked: true,
            remaining_ast_violations: 0,
            static_checks_passed: true,
            static_checks_summary: "tsc · eslint · build · ast-grep==0",
            tests_passed: true,
            tests_summary: "Playwright E2E parity 4/4 · 0 console errors",
            zero_console_errors: true,
            no_new_suppressions: true,
            screenshot_pairs: INITIAL_DEMO_RUNS[0].waves[2].verification
              ?.screenshot_pairs ?? [],
            wave_cost_usd:
              resolved.effective.coding_provider === "ollama" ? 0 : 0.09,
            git_diff: `--- a/app.js\n+++ b/${outDir}/src/state/store.ts\n@@ -1,4 +1,9 @@\n-var state = {};\n-document.getElementById("app").innerHTML = "Ready";\n+export interface AppState {\n+  ready: boolean;\n+}\n+\n+export const initialState: AppState = {\n+  ready: true,\n+};`,
            degraded_mode: false,
          },
        },
        {
          wave_index: 3,
          title: "Reusable Components",
          wave_kind: "components",
          status: "pending",
          files: [`${outDir}/src/components/AppShell.tsx`],
          depends_on_waves: [2],
          scc_groups: [],
          deprecation_hits: [],
          verification: null,
        },
        {
          wave_index: 4,
          title: "Pages & Routes",
          wave_kind: "pages_routes",
          status: "pending",
          files: [`${outDir}/src/pages/IndexPage.tsx`],
          depends_on_waves: [3],
          scc_groups: [],
          deprecation_hits: [],
          verification: null,
        },
        ...(includeCutover
          ? [
              {
                wave_index: 5,
                title: "Final Cutover Wave",
                wave_kind: "cutover" as const,
                status: "pending" as const,
                files: ["package.json", "index.html"],
                depends_on_waves: [4],
                scc_groups: [],
                deprecation_hits: [],
                verification: null,
              },
            ]
          : []),
      ]
    : [
        {
          wave_index: 1,
          title: "Wave 1 · Leaf Core Modules",
          wave_kind: "in_place",
          status: "awaiting_hitl",
          files: ["shared/schemas.py"],
          depends_on_waves: [],
          scc_groups: [],
          deprecation_hits: [
            {
              id: `${migrationId}-py1`,
              file_path: "shared/schemas.py",
              language: "python",
              symbol_fqn: "BaseSchema.Config",
              line_start: 10,
              line_end: 12,
              rule_id: spec.blueprint.preset_id ?? "custom-rule",
              matched_snippet: "class Config:\n    orm_mode = True",
              replacement_hint: "Upgrade to target API contract",
              wave_index: 1,
            },
          ],
          verification: {
            wave_index: 1,
            track: spec.blueprint.track,
            baseline_checked: true,
            remaining_ast_violations: 0,
            static_checks_passed: true,
            static_checks_summary: "ruff · ty · ast-grep==0",
            tests_passed: true,
            tests_summary: "pytest passed in offline py312 sandbox",
            zero_console_errors: null,
            no_new_suppressions: true,
            screenshot_pairs: [],
            wave_cost_usd:
              resolved.effective.coding_provider === "ollama" ? 0 : 0.04,
            git_diff: `--- a/shared/schemas.py\n+++ b/shared/schemas.py\n@@ -1,6 +1,6 @@\n-from pydantic import BaseModel\n+from pydantic import BaseModel, ConfigDict\n \n class BaseSchema(BaseModel):\n-    class Config:\n-        orm_mode = True\n+    model_config = ConfigDict(from_attributes=True)`,
            degraded_mode: false,
          },
        },
        {
          wave_index: 2,
          title: "Wave 2 · Downstream Services",
          wave_kind: "in_place",
          status: "pending",
          files: ["order_service/api.py", "inventory_service/api.py"],
          depends_on_waves: [1],
          scc_groups: [],
          deprecation_hits: [],
          verification: null,
        },
      ];

  const awaitingWave =
    waves.find((w) => w.status === "awaiting_hitl") ?? waves[0];

  return {
    migration_id: migrationId,
    title,
    status: "awaiting_hitl",
    spec: { ...spec, migration_id: migrationId },
    persona,
    effective_routing: resolved.effective,
    restricted_fallback_applied: resolved.restrictedFallbackApplied,
    created_at: new Date().toISOString(),
    total_cost_usd: waves.reduce(
      (sum, w) => sum + (w.verification?.wave_cost_usd ?? 0),
      0,
    ),
    total_ast_hits_initial: Math.max(
      4,
      waves.reduce((sum, w) => sum + w.deprecation_hits.length, 0) + 3,
    ),
    total_ast_hits_remaining: 1,
    waves,
    active_wave_index: awaitingWave.wave_index,
  };
}

export const useWarRoomStore = create<WarRoomState>((set, get) => ({
  providers: DEFAULT_PROVIDERS,
  scenarios: DEMO_SCENARIOS,
  backendOnline: false,
  bootstrapped: false,

  runs: INITIAL_DEMO_RUNS,
  activeRunId: INITIAL_DEMO_RUNS[0].migration_id,
  selectedWaveIndex: INITIAL_DEMO_RUNS[0].active_wave_index,
  activeInspectorTab: "diff",

  eventsByRun: DEMO_EVENTS_BY_RUN,
  streamMode: "demo",

  persona: {
    tenant_id: "platform-eng",
    clearance: "public",
  },
  routing: {
    fast_provider: "ollama",
    fast_model: "qwen2.5:7b",
    coding_provider: "anthropic",
    coding_model: "claude-sonnet-4-20250514",
    max_run_budget_usd: 2.5,
    allow_cloud_override_on_restricted: false,
  },

  wizardOpen: false,
  commandPaletteOpen: false,
  submittingDecision: false,
  lastIdempotencyKey: null,

  bootstrap: async () => {
    if (get().bootstrapped) return;
    set({ bootstrapped: true });
    try {
      const [providers, scenarios] = await Promise.all([
        fetchProviders(),
        fetchScenarios(),
      ]);
      const liveRuns = await fetchMigrations(get().persona).catch(() => []);
      set((state) => {
        const mergedRuns =
          liveRuns.length > 0 ? [...liveRuns, ...state.runs] : state.runs;
        return {
          providers: providers.length > 0 ? providers : state.providers,
          scenarios: scenarios.length > 0 ? scenarios : state.scenarios,
          runs: mergedRuns,
          backendOnline: true,
        };
      });
    } catch {
      set({ backendOnline: false, streamMode: "demo" });
    }
  },

  selectRun: (migrationId) => {
    const run = get().runs.find((r) => r.migration_id === migrationId);
    if (!run) return;
    set({
      activeRunId: run.migration_id,
      selectedWaveIndex: run.active_wave_index,
      persona: run.persona,
      routing: run.spec.routing,
    });
  },

  selectWave: (waveIndex) => {
    set({ selectedWaveIndex: waveIndex });
  },

  setInspectorTab: (tab) => {
    set({ activeInspectorTab: tab });
  },

  setPersona: (patch) => {
    set((state) => ({
      persona: { ...state.persona, ...patch },
    }));
  },

  updateRouting: (patch) => {
    set((state) => ({
      routing: { ...state.routing, ...patch },
    }));
  },

  setWizardOpen: (open) => set({ wizardOpen: open }),
  setCommandPaletteOpen: (open) => set({ commandPaletteOpen: open }),
  setStreamMode: (mode) => set({ streamMode: mode }),

  appendEvent: (runId, event) => {
    set((state) => {
      const existing = state.eventsByRun[runId] ?? [];
      if (existing.some((e) => e.id === event.id)) return state;
      return {
        eventsByRun: {
          ...state.eventsByRun,
          [runId]: [...existing, event],
        },
      };
    });
  },

  launchMigration: async (spec) => {
    const { persona, scenarios, backendOnline } = get();
    if (backendOnline) {
      try {
        const liveRun = await createMigrationRun(spec, persona);
        set((state) => ({
          runs: [liveRun, ...state.runs],
          activeRunId: liveRun.migration_id,
          selectedWaveIndex: liveRun.active_wave_index,
          wizardOpen: false,
          streamMode: "live",
        }));
        return { run: liveRun, mode: "live" };
      } catch {
        // Gracefully fall back to local simulation if backend fails or is offline
      }
    }

    const simulated = buildSimulatedRun(spec, persona, scenarios);
    const startEvt: AguiEvent = {
      id: `evt-start-${Date.now()}`,
      type: "RUN_STARTED",
      timestamp: new Date().toISOString(),
      run_id: simulated.migration_id,
      title: simulated.title,
      track: simulated.spec.blueprint.track,
      fast_model: `${simulated.effective_routing.fast_provider}/${simulated.effective_routing.fast_model}`,
      coding_model: `${simulated.effective_routing.coding_provider}/${simulated.effective_routing.coding_model}`,
      restricted_fallback_applied: simulated.restricted_fallback_applied,
    };
    const hitlWave =
      simulated.waves.find((w) => w.status === "awaiting_hitl") ??
      simulated.waves[0];
    const hitlEvt: AguiEvent = {
      id: `evt-hitl-${Date.now() + 1}`,
      type: "HITL_INTERRUPT",
      timestamp: new Date().toISOString(),
      run_id: simulated.migration_id,
      wave_index: hitlWave.wave_index,
      wave_title: hitlWave.title,
      remaining_ast_violations: 0,
      tests_passed: true,
      wave_cost_usd: hitlWave.verification?.wave_cost_usd ?? 0,
      message: simulated.restricted_fallback_applied
        ? "Restricted clearance enforced Local Ollama fallback. Wave verified and paused for HITL approval."
        : "Wave verified in offline sandbox and paused for HITL review.",
    };

    set((state) => ({
      runs: [simulated, ...state.runs],
      activeRunId: simulated.migration_id,
      selectedWaveIndex: hitlWave.wave_index,
      wizardOpen: false,
      streamMode: "demo",
      eventsByRun: {
        ...state.eventsByRun,
        [simulated.migration_id]: [startEvt, hitlEvt],
      },
    }));

    return { run: simulated, mode: "demo" };
  },

  decideWave: async (waveIndex, action, reviewerNotes) => {
    const { activeRunId, persona, backendOnline } = get();
    const idempotencyKey = generateIdempotencyKey(
      activeRunId,
      waveIndex,
      action,
    );
    set({ submittingDecision: true, lastIdempotencyKey: idempotencyKey });

    let mode: "live" | "demo" = "demo";
    if (backendOnline) {
      try {
        await submitWaveDecision(
          activeRunId,
          waveIndex,
          { action, reviewer_notes: reviewerNotes },
          persona,
          idempotencyKey,
        );
        mode = "live";
      } catch {
        mode = "demo";
      }
    }

    set((state) => {
      const updatedRuns = state.runs.map((run) => {
        if (run.migration_id !== activeRunId) return run;

        const nextStatus: WaveStatus =
          action === "approve"
            ? "verified"
            : action === "revise"
              ? "migrating"
              : "rejected";

        let promotedNextWave = false;
        const nextWaves = run.waves.map((w) => {
          if (w.wave_index === waveIndex) {
            return {
              ...w,
              status: nextStatus,
              reviewer_notes: reviewerNotes,
            };
          }
          if (
            action === "approve" &&
            !promotedNextWave &&
            w.wave_index > waveIndex &&
            w.status === "pending"
          ) {
            promotedNextWave = true;
            return {
              ...w,
              status: "awaiting_hitl" as WaveStatus,
              verification: w.verification ?? {
                wave_index: w.wave_index,
                track: run.spec.blueprint.track,
                baseline_checked: true,
                remaining_ast_violations: 0,
                static_checks_passed: true,
                static_checks_summary: "Verified cleanly in offline sandbox",
                tests_passed: true,
                tests_summary: "All wave checks green",
                zero_console_errors:
                  run.spec.blueprint.track === "framework_modernization"
                    ? true
                    : null,
                no_new_suppressions: true,
                screenshot_pairs: [],
                wave_cost_usd:
                  run.effective_routing.coding_provider === "ollama" ? 0 : 0.08,
                git_diff: `--- a/${w.files[0] ?? "module"}\n+++ b/${w.files[0] ?? "module"}\n@@ -1,2 +1,3 @@\n-// Legacy wave ${w.wave_index} implementation\n+// Migrated wave ${w.wave_index} implementation\n+export const waveVerified = true;`,
                degraded_mode: false,
              },
            };
          }
          return w;
        });

        const allVerified = nextWaves.every((w) => w.status === "verified");
        const nextActiveWave =
          nextWaves.find((w) => w.status === "awaiting_hitl")?.wave_index ??
          waveIndex;

        return {
          ...run,
          waves: nextWaves,
          active_wave_index: nextActiveWave,
          status:
            action === "reject"
              ? ("aborted" as const)
              : allVerified
                ? ("completed" as const)
                : action === "revise"
                  ? ("running" as const)
                  : ("awaiting_hitl" as const),
          total_ast_hits_remaining:
            action === "approve"
              ? Math.max(0, run.total_ast_hits_remaining - 2)
              : run.total_ast_hits_remaining,
        };
      });

      const decisionEvent: AguiEvent = {
        id: `evt-dec-${Date.now()}`,
        type: "STATE_DELTA",
        timestamp: new Date().toISOString(),
        run_id: activeRunId,
        wave_index: waveIndex,
        wave_status:
          action === "approve"
            ? "verified"
            : action === "revise"
              ? "migrating"
              : "rejected",
        summary:
          action === "approve"
            ? `Wave ${waveIndex} PR approved (Idempotency-Key: ${idempotencyKey}). FalkorDB state committed.`
            : action === "revise"
              ? `Wave ${waveIndex} sent back for revision${reviewerNotes ? `: "${reviewerNotes}"` : ""}.`
              : `Wave ${waveIndex} rolled back & rejected. Prior approved waves preserved.`,
      };

      const existingEvts = state.eventsByRun[activeRunId] ?? [];
      const currentRun = updatedRuns.find((r) => r.migration_id === activeRunId);

      return {
        runs: updatedRuns,
        selectedWaveIndex: currentRun?.active_wave_index ?? waveIndex,
        submittingDecision: false,
        eventsByRun: {
          ...state.eventsByRun,
          [activeRunId]: [...existingEvts, decisionEvent],
        },
      };
    });

    return { idempotencyKey, mode };
  },
}));
