"use client";

import * as React from "react";
import * as Dialog from "@radix-ui/react-dialog";
import {
  CheckCircle2,
  Code2,
  FileUp,
  FolderGit2,
  GitBranch,
  Layers,
  Play,
  Shield,
  Sparkles,
  Upload,
  X,
} from "lucide-react";
import { toast } from "sonner";
import {
  Badge,
  Button,
  Input,
  SelectNative,
  Textarea,
} from "@/components/ui/primitives";
import { ProviderPrivacyBar } from "@/components/provider-privacy-bar";
import { uploadCustomMigrationDoc } from "@/lib/api-client";
import type {
  ClearanceLevel,
  FrontendFramework,
  FrontendLanguage,
  FrontendStateLib,
  FrontendStyling,
  FrontendTargetOptions,
  HitlMode,
  MigrationSpec,
  MigrationTrack,
  ProviderAvailability,
  ProviderRoutingConfig,
  ScenarioDescriptor,
  TargetSourceType,
} from "@/lib/api-types";
import { cn } from "@/lib/utils";

const TRACK_A_PRESETS = [
  { id: "pydantic-v1-to-v2", label: "Pydantic V1 → V2" },
  { id: "sqlalchemy-14-to-20", label: "SQLAlchemy 1.4 → 2.0" },
  { id: "fastapi-lifespan", label: "FastAPI Lifespan" },
  { id: "datetime-utc", label: "Python datetime UTC" },
  { id: "typing-py312", label: "Python 3.12 Typing & importlib" },
  { id: "multihop-cascade", label: "Multi-Hop Schema Cascade" },
];

const TRACK_B_PRESETS = [
  {
    id: "html-to-react-vite",
    label: "Vanilla HTML/CSS/JS → React + Vite",
    options: {
      framework: "react_vite" as FrontendFramework,
      language: "ts" as FrontendLanguage,
      styling: "tailwind" as FrontendStyling,
      state_lib: "context" as FrontendStateLib,
      output_dir: "modernized",
      include_cutover_wave: true,
    },
  },
  {
    id: "html-to-nextjs-app",
    label: "Vanilla HTML/CSS/JS → Next.js App Router",
    options: {
      framework: "nextjs_app" as FrontendFramework,
      language: "ts" as FrontendLanguage,
      styling: "css_modules" as FrontendStyling,
      state_lib: "context" as FrontendStateLib,
      output_dir: "modernized",
      include_cutover_wave: false,
    },
  },
  {
    id: "jquery-to-react-zustand",
    label: "jQuery / Imperative DOM → React + Zustand",
    options: {
      framework: "react_vite" as FrontendFramework,
      language: "ts" as FrontendLanguage,
      styling: "tailwind" as FrontendStyling,
      state_lib: "zustand" as FrontendStateLib,
      output_dir: "modernized",
      include_cutover_wave: false,
    },
  },
];

export interface MigrationWizardProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  scenarios: ScenarioDescriptor[];
  providers: ProviderAvailability[];
  routing: ProviderRoutingConfig;
  clearance: ClearanceLevel;
  tenantId: string;
  backendOnline: boolean;
  onUpdateRouting: (patch: Partial<ProviderRoutingConfig>) => void;
  onChangeClearance: (clearance: ClearanceLevel) => void;
  onLaunch: (spec: MigrationSpec) => Promise<void>;
  inline?: boolean;
}

export function MigrationWizardForm({
  scenarios,
  providers,
  routing,
  clearance,
  tenantId,
  backendOnline,
  onUpdateRouting,
  onChangeClearance,
  onLaunch,
  onClose,
}: Omit<MigrationWizardProps, "open" | "onOpenChange" | "inline"> & {
  onClose?: () => void;
}) {
  const [sourceType, setSourceType] =
    React.useState<TargetSourceType>("demo_scenario");
  const [selectedScenarioId, setSelectedScenarioId] =
    React.useState<string>("scenario-08");
  const [localPath, setLocalPath] = React.useState<string>(
    "demo_env/target_repo_web",
  );
  const [gitUrl, setGitUrl] = React.useState<string>(
    "https://github.com/example-org/legacy-storefront.git",
  );
  const [baseRef, setBaseRef] = React.useState<string>("HEAD");

  const [track, setTrack] = React.useState<MigrationTrack>(
    "framework_modernization",
  );
  const [presetId, setPresetId] = React.useState<string>("html-to-react-vite");
  const [frontendOptions, setFrontendOptions] =
    React.useState<FrontendTargetOptions>({
      framework: "react_vite",
      language: "ts",
      styling: "tailwind",
      state_lib: "context",
      output_dir: "modernized",
      include_cutover_wave: true,
      strangler_fig_proxy: false,
    });

  const [hitlMode, setHitlMode] = React.useState<HitlMode>("per_wave");
  const [enableParallelDomains, setEnableParallelDomains] =
    React.useState<boolean>(false);
  const [maxParallelDomains, setMaxParallelDomains] = React.useState<number>(3);

  const [customInstructions, setCustomInstructions] =
    React.useState<string>("");
  const [uploadedDocs, setUploadedDocs] = React.useState<
    Array<{ id: string; filename: string }>
  >([]);
  const [maxFilesPerWave, setMaxFilesPerWave] = React.useState<number>(5);
  const [strictTypecheck, setStrictTypecheck] = React.useState<boolean>(true);
  const [launching, setLaunching] = React.useState<boolean>(false);

  const trackAScenarios = scenarios.filter(
    (s) => s.category === "track_a_python",
  );
  const trackBScenarios = scenarios.filter((s) => s.category === "track_b_web");

  const handleSelectScenario = (scenario: ScenarioDescriptor) => {
    setSelectedScenarioId(scenario.id);
    setTrack(scenario.track);
    setPresetId(scenario.preset_id);
    setBaseRef(scenario.branch);
    if (scenario.default_frontend_options) {
      setFrontendOptions(scenario.default_frontend_options);
    }
    if (scenario.recommended_clearance) {
      onChangeClearance(scenario.recommended_clearance);
    }
  };

  const handleDocUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (backendOnline) {
      try {
        const res = await uploadCustomMigrationDoc(file, {
          tenant_id: tenantId,
          clearance,
        });
        setUploadedDocs((prev) => [
          ...prev,
          { id: res.doc_id, filename: res.filename },
        ]);
        toast.success(`Indexed custom guide: ${res.filename}`);
        return;
      } catch {
        // fall through to offline local attachment
      }
    }
    const localId = `doc-local-${Date.now()}`;
    setUploadedDocs((prev) => [
      ...prev,
      { id: localId, filename: file.name },
    ]);
    toast.info(`Attached ${file.name} for migration run`);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLaunching(true);
    try {
      const spec: MigrationSpec = {
        target: {
          source_type: sourceType,
          scenario_id:
            sourceType === "demo_scenario" ? selectedScenarioId : null,
          local_path: sourceType === "local_path" ? localPath : null,
          git_url: sourceType === "git_url" ? gitUrl : null,
          base_ref: baseRef || "HEAD",
        },
        blueprint: {
          track,
          preset_id: track === "custom" ? null : presetId,
          frontend_options:
            track === "framework_modernization" ? frontendOptions : null,
          custom_instructions:
            track === "custom" || customInstructions.trim()
              ? customInstructions.trim()
              : null,
          uploaded_doc_ids: uploadedDocs.map((d) => d.id),
          hitl_mode: hitlMode,
          enable_parallel_domains: enableParallelDomains,
          max_parallel_domains: maxParallelDomains,
        },
        routing,
        max_files_per_wave: maxFilesPerWave,
        strict_typecheck: strictTypecheck,
      };
      await onLaunch(spec);
    } finally {
      setLaunching(false);
    }
  };

  return (
    <form
      onSubmit={handleSubmit}
      className="flex max-h-[82vh] flex-col overflow-hidden"
      data-testid="migration-wizard-form"
    >
      <div className="flex-1 space-y-5 overflow-y-auto px-5 py-4">
        {/* Section 1: Target Codebase Source */}
        <section className="space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[var(--fg-secondary)]">
              <FolderGit2 className="h-3.5 w-3.5 text-indigo-500" />
              1. Target Codebase Source
            </h3>
            <div className="inline-flex rounded-md border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-0.5">
              {(
                [
                  { id: "demo_scenario", label: "Bundled 10 Scenarios" },
                  { id: "local_path", label: "Local Directory / Repo" },
                  { id: "git_url", label: "Git Clone URL" },
                ] as const
              ).map((tab) => (
                <button
                  key={tab.id}
                  type="button"
                  data-testid={`source-tab-${tab.id}`}
                  onClick={() => setSourceType(tab.id)}
                  className={cn(
                    "rounded px-2.5 py-1 text-[11px] font-medium transition-colors cursor-pointer",
                    sourceType === tab.id
                      ? "bg-[var(--bg-surface)] text-[var(--fg-primary)] shadow-2xs"
                      : "text-[var(--fg-muted)] hover:text-[var(--fg-primary)]",
                  )}
                >
                  {tab.label}
                </button>
              ))}
            </div>
          </div>

          {sourceType === "demo_scenario" && (
            <div className="grid gap-3 md:grid-cols-2">
              {/* Track A Group */}
              <div className="space-y-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3">
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-semibold text-[var(--fg-primary)]">
                    Track A · Python & Security (01–07)
                  </span>
                  <Badge variant="neutral">{trackAScenarios.length}</Badge>
                </div>
                <div className="max-h-52 space-y-1.5 overflow-y-auto pr-1">
                  {trackAScenarios.map((s) => (
                    <button
                      key={s.id}
                      type="button"
                      data-testid={`scenario-card-${s.id}`}
                      onClick={() => handleSelectScenario(s)}
                      className={cn(
                        "flex w-full flex-col gap-0.5 rounded-md border p-2 text-left transition-colors cursor-pointer",
                        selectedScenarioId === s.id
                          ? "border-indigo-500 bg-indigo-500/10"
                          : "border-[var(--border-subtle)] bg-[var(--bg-surface)] hover:border-[var(--border-strong)]",
                      )}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-medium text-[var(--fg-primary)]">
                          <span className="mr-1.5 font-mono text-[10px] text-[var(--fg-muted)]">
                            #{s.code}
                          </span>
                          {s.title}
                        </span>
                        {s.security_scenario ? (
                          <Badge variant="amber">
                            <Shield className="h-2.5 w-2.5" />
                            Restricted
                          </Badge>
                        ) : (
                          <Badge variant="neutral">
                            {s.expected_waves}w
                          </Badge>
                        )}
                      </div>
                      <p className="line-clamp-2 text-[11px] text-[var(--fg-muted)]">
                        {s.description}
                      </p>
                    </button>
                  ))}
                </div>
              </div>

              {/* Track B Group */}
              <div className="space-y-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3">
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-semibold text-[var(--fg-primary)]">
                    Track B · Web Modernization (08–10)
                  </span>
                  <Badge variant="indigo">{trackBScenarios.length}</Badge>
                </div>
                <div className="space-y-1.5">
                  {trackBScenarios.map((s) => (
                    <button
                      key={s.id}
                      type="button"
                      data-testid={`scenario-card-${s.id}`}
                      onClick={() => handleSelectScenario(s)}
                      className={cn(
                        "flex w-full flex-col gap-0.5 rounded-md border p-2 text-left transition-colors cursor-pointer",
                        selectedScenarioId === s.id
                          ? "border-indigo-500 bg-indigo-500/10"
                          : "border-[var(--border-subtle)] bg-[var(--bg-surface)] hover:border-[var(--border-strong)]",
                      )}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-medium text-[var(--fg-primary)]">
                          <span className="mr-1.5 font-mono text-[10px] text-[var(--fg-muted)]">
                            #{s.code}
                          </span>
                          {s.title}
                        </span>
                        <Badge variant="indigo">{s.expected_waves}w</Badge>
                      </div>
                      <p className="line-clamp-2 text-[11px] text-[var(--fg-muted)]">
                        {s.description}
                      </p>
                    </button>
                  ))}
                </div>
              </div>
            </div>
          )}

          {sourceType === "local_path" && (
            <div className="grid gap-3 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3 sm:grid-cols-3">
              <div className="sm:col-span-2">
                <label
                  htmlFor="local-path-input"
                  className="mb-1 block text-[11px] font-medium text-[var(--fg-secondary)]"
                >
                  Local Directory or Git Repo Path
                </label>
                <Input
                  id="local-path-input"
                  value={localPath}
                  onChange={(e) => setLocalPath(e.target.value)}
                  placeholder="/path/to/repository"
                  className="font-mono"
                />
              </div>
              <div>
                <label
                  htmlFor="local-ref-input"
                  className="mb-1 block text-[11px] font-medium text-[var(--fg-secondary)]"
                >
                  Base Git Ref
                </label>
                <Input
                  id="local-ref-input"
                  value={baseRef}
                  onChange={(e) => setBaseRef(e.target.value)}
                  placeholder="HEAD"
                  className="font-mono"
                />
              </div>
            </div>
          )}

          {sourceType === "git_url" && (
            <div className="space-y-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3">
              <div className="grid gap-3 sm:grid-cols-3">
                <div className="sm:col-span-2">
                  <label
                    htmlFor="git-url-input"
                    className="mb-1 block text-[11px] font-medium text-[var(--fg-secondary)]"
                  >
                    Remote Git Clone URL
                  </label>
                  <Input
                    id="git-url-input"
                    value={gitUrl}
                    onChange={(e) => setGitUrl(e.target.value)}
                    placeholder="https://github.com/org/repo.git"
                    className="font-mono"
                  />
                </div>
                <div>
                  <label
                    htmlFor="git-ref-input"
                    className="mb-1 block text-[11px] font-medium text-[var(--fg-secondary)]"
                  >
                    Branch / Ref
                  </label>
                  <Input
                    id="git-ref-input"
                    value={baseRef}
                    onChange={(e) => setBaseRef(e.target.value)}
                    placeholder="main"
                    className="font-mono"
                  />
                </div>
              </div>
              <p className="flex items-center gap-1.5 text-[11px] text-[var(--fg-muted)]">
                <GitBranch className="h-3 w-3 text-emerald-500" />
                Cloned into an isolated local workspace with a local migration
                branch. MigrateForge never pushes to remote origins.
              </p>
            </div>
          )}
        </section>

        {/* Section 2: Migration Track & Blueprint */}
        <section className="space-y-3">
          <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[var(--fg-secondary)]">
            <Layers className="h-3.5 w-3.5 text-indigo-500" />
            2. Migration Track & Blueprint
          </h3>

          <div className="grid gap-2 sm:grid-cols-3">
            {(
              [
                {
                  id: "in_place_upgrade",
                  title: "Track A · In-Place Upgrade",
                  desc: "Leaf-first Python API/library upgrades (Pydantic V2, SQLAlchemy 2.0, FastAPI).",
                },
                {
                  id: "framework_modernization",
                  title: "Track B · Frontend Modernization",
                  desc: "Side-by-side Vanilla HTML/CSS/JS or jQuery → React+Vite or Next.js.",
                },
                {
                  id: "custom",
                  title: "Custom Migration Mode",
                  desc: "Upload custom migration guides & attach bespoke instructions.",
                },
              ] as const
            ).map((item) => (
              <button
                key={item.id}
                type="button"
                data-testid={`track-option-${item.id}`}
                onClick={() => {
                  setTrack(item.id);
                  if (item.id === "in_place_upgrade") {
                    setPresetId("pydantic-v1-to-v2");
                  } else if (item.id === "framework_modernization") {
                    setPresetId("html-to-react-vite");
                  }
                }}
                className={cn(
                  "flex flex-col gap-1 rounded-lg border p-3 text-left transition-colors cursor-pointer",
                  track === item.id
                    ? "border-indigo-500 bg-indigo-500/10"
                    : "border-[var(--border-subtle)] bg-[var(--bg-canvas)] hover:border-[var(--border-strong)]",
                )}
              >
                <span className="text-xs font-semibold text-[var(--fg-primary)]">
                  {item.title}
                </span>
                <span className="text-[11px] text-[var(--fg-muted)]">
                  {item.desc}
                </span>
              </button>
            ))}
          </div>

          {track === "in_place_upgrade" && (
            <div className="grid gap-3 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3 sm:grid-cols-3">
              <div>
                <label
                  htmlFor="track-a-preset"
                  className="mb-1 block text-[11px] font-medium text-[var(--fg-secondary)]"
                >
                  Upgrade Blueprint Preset
                </label>
                <SelectNative
                  id="track-a-preset"
                  value={presetId}
                  onChange={(e) => setPresetId(e.target.value)}
                  className="w-full"
                >
                  {TRACK_A_PRESETS.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.label}
                    </option>
                  ))}
                </SelectNative>
              </div>
              <div>
                <label
                  htmlFor="max-files-wave"
                  className="mb-1 block text-[11px] font-medium text-[var(--fg-secondary)]"
                >
                  Max Files per Wave
                </label>
                <Input
                  id="max-files-wave"
                  type="number"
                  min={1}
                  max={12}
                  value={maxFilesPerWave}
                  onChange={(e) => setMaxFilesPerWave(Number(e.target.value))}
                  className="font-mono"
                />
              </div>
              <div className="flex items-end pb-1">
                <label className="flex items-center gap-2 text-xs text-[var(--fg-primary)] cursor-pointer">
                  <input
                    type="checkbox"
                    checked={strictTypecheck}
                    onChange={(e) => setStrictTypecheck(e.target.checked)}
                    className="h-3.5 w-3.5 accent-indigo-600"
                  />
                  Strict ty + ruff + ast-grep==0
                </label>
              </div>
            </div>
          )}

          {track === "framework_modernization" && (
            <div
              data-testid="track-b-frontend-options"
              className="space-y-3 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="flex items-center gap-1.5 text-[11px] font-semibold text-[var(--fg-primary)]">
                  <Code2 className="h-3.5 w-3.5 text-indigo-500" />
                  Frontend Architecture Options
                </span>
                <div className="flex flex-wrap gap-1.5">
                  {TRACK_B_PRESETS.map((preset) => (
                    <button
                      key={preset.id}
                      type="button"
                      onClick={() => {
                        setPresetId(preset.id);
                        setFrontendOptions(preset.options);
                      }}
                      className={cn(
                        "rounded-md border px-2 py-0.5 text-[11px] transition-colors cursor-pointer",
                        presetId === preset.id
                          ? "border-indigo-500 bg-indigo-500/15 text-indigo-600 dark:text-indigo-300"
                          : "border-[var(--border-subtle)] text-[var(--fg-muted)] hover:text-[var(--fg-primary)]",
                      )}
                    >
                      {preset.label}
                    </button>
                  ))}
                </div>
              </div>

              <div className="grid gap-3 sm:grid-cols-3">
                <div>
                  <label
                    htmlFor="fe-framework"
                    className="mb-1 block text-[11px] font-medium text-[var(--fg-secondary)]"
                  >
                    Target Framework
                  </label>
                  <SelectNative
                    id="fe-framework"
                    aria-label="Target framework"
                    value={frontendOptions.framework}
                    onChange={(e) =>
                      setFrontendOptions((o) => ({
                        ...o,
                        framework: e.target.value as FrontendFramework,
                      }))
                    }
                    className="w-full"
                  >
                    <option value="react_vite">React + Vite (react_vite)</option>
                    <option value="nextjs_app">
                      Next.js App Router (nextjs_app)
                    </option>
                    <option value="nextjs_pages">
                      Next.js Pages Router (nextjs_pages)
                    </option>
                  </SelectNative>
                </div>

                <div>
                  <label
                    htmlFor="fe-language"
                    className="mb-1 block text-[11px] font-medium text-[var(--fg-secondary)]"
                  >
                    Language
                  </label>
                  <SelectNative
                    id="fe-language"
                    aria-label="Target language"
                    value={frontendOptions.language}
                    onChange={(e) =>
                      setFrontendOptions((o) => ({
                        ...o,
                        language: e.target.value as FrontendLanguage,
                      }))
                    }
                    className="w-full"
                  >
                    <option value="ts">TypeScript (ts)</option>
                    <option value="js">JavaScript (js)</option>
                  </SelectNative>
                </div>

                <div>
                  <label
                    htmlFor="fe-styling"
                    className="mb-1 block text-[11px] font-medium text-[var(--fg-secondary)]"
                  >
                    Styling Strategy
                  </label>
                  <SelectNative
                    id="fe-styling"
                    aria-label="Styling strategy"
                    value={frontendOptions.styling}
                    onChange={(e) =>
                      setFrontendOptions((o) => ({
                        ...o,
                        styling: e.target.value as FrontendStyling,
                      }))
                    }
                    className="w-full"
                  >
                    <option value="tailwind">Tailwind CSS (tailwind)</option>
                    <option value="css_modules">CSS Modules (css_modules)</option>
                    <option value="raw_css">Raw CSS (raw_css)</option>
                  </SelectNative>
                </div>

                <div>
                  <label
                    htmlFor="fe-state"
                    className="mb-1 block text-[11px] font-medium text-[var(--fg-secondary)]"
                  >
                    State Management
                  </label>
                  <SelectNative
                    id="fe-state"
                    aria-label="State library"
                    value={frontendOptions.state_lib}
                    onChange={(e) =>
                      setFrontendOptions((o) => ({
                        ...o,
                        state_lib: e.target.value as FrontendStateLib,
                      }))
                    }
                    className="w-full"
                  >
                    <option value="context">React Context (context)</option>
                    <option value="zustand">Zustand Store (zustand)</option>
                  </SelectNative>
                </div>

                <div>
                  <label
                    htmlFor="fe-output-dir"
                    className="mb-1 block text-[11px] font-medium text-[var(--fg-secondary)]"
                  >
                    Side-by-Side Output Dir
                  </label>
                  <Input
                    id="fe-output-dir"
                    aria-label="Side-by-side output dir"
                    value={frontendOptions.output_dir}
                    onChange={(e) =>
                      setFrontendOptions((o) => ({
                        ...o,
                        output_dir: e.target.value,
                      }))
                    }
                    placeholder="modernized"
                    className="font-mono"
                  />
                </div>

                <div className="flex flex-col justify-end gap-1.5 pb-0.5">
                  <label className="flex items-center gap-2 text-xs text-[var(--fg-primary)] cursor-pointer">
                    <input
                      type="checkbox"
                      data-testid="cutover-wave-toggle"
                      checked={frontendOptions.include_cutover_wave}
                      onChange={(e) =>
                        setFrontendOptions((o) => ({
                          ...o,
                          include_cutover_wave: e.target.checked,
                        }))
                      }
                      className="h-3.5 w-3.5 accent-indigo-600"
                    />
                    Include Final Cutover Wave
                  </label>
                  <label className="flex items-center gap-2 text-xs text-[var(--fg-primary)] cursor-pointer">
                    <input
                      type="checkbox"
                      data-testid="strangler-fig-proxy-toggle"
                      checked={Boolean(frontendOptions.strangler_fig_proxy)}
                      onChange={(e) =>
                        setFrontendOptions((o) => ({
                          ...o,
                          strangler_fig_proxy: e.target.checked,
                        }))
                      }
                      className="h-3.5 w-3.5 accent-indigo-600"
                    />
                    Strangler-Fig Proxy Rollout
                  </label>
                </div>
              </div>
            </div>
          )}

          {track === "custom" && (
            <div
              data-testid="custom-migration-options"
              className="space-y-3 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3"
            >
              <div>
                <label
                  htmlFor="custom-instructions-input"
                  className="mb-1 block text-[11px] font-medium text-[var(--fg-secondary)]"
                >
                  Custom Migration Instructions
                </label>
                <Textarea
                  id="custom-instructions-input"
                  value={customInstructions}
                  onChange={(e) => setCustomInstructions(e.target.value)}
                  placeholder="Describe target API contracts, forbidden legacy patterns, wave order constraints, and custom verification commands..."
                />
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2">
                <label className="inline-flex items-center gap-1.5 rounded-md border border-dashed border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 py-1.5 text-xs font-medium text-[var(--fg-primary)] hover:bg-[var(--bg-elevated)] cursor-pointer">
                  <Upload className="h-3.5 w-3.5 text-indigo-500" />
                  Upload Migration Guide (.md / .pdf / .txt)
                  <input
                    type="file"
                    accept=".md,.pdf,.txt"
                    onChange={handleDocUpload}
                    className="hidden"
                    data-testid="custom-doc-upload-input"
                  />
                </label>

                <div className="flex flex-wrap gap-1.5">
                  {uploadedDocs.map((doc) => (
                    <Badge key={doc.id} variant="indigo">
                      <FileUp className="h-3 w-3" />
                      {doc.filename}
                    </Badge>
                  ))}
                </div>
              </div>
            </div>
          )}
        </section>

        {/* Large-Repo Scale Controls (500-1,000+ file repos) */}
        <section
          data-testid="large-repo-scale-controls"
          className="space-y-2.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3"
        >
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-[var(--fg-secondary)]">
              Large-Repo Scale Controls
            </span>
            <Badge variant="neutral">500–1,000+ files ready</Badge>
          </div>

          <div className="grid gap-3 sm:grid-cols-4">
            <div>
              <label
                htmlFor="scale-hitl-mode"
                className="mb-1 block text-[11px] font-medium text-[var(--fg-secondary)]"
              >
                HITL Mode
              </label>
              <SelectNative
                id="scale-hitl-mode"
                aria-label="HITL Mode"
                value={hitlMode}
                onChange={(e) => setHitlMode(e.target.value as HitlMode)}
                className="w-full"
              >
                <option value="per_wave">Per Wave</option>
                <option value="per_milestone">Per Domain Milestone</option>
              </SelectNative>
            </div>

            <div>
              <label
                htmlFor="scale-max-files"
                className="mb-1 block text-[11px] font-medium text-[var(--fg-secondary)]"
              >
                Max Files Per Wave (2–15)
              </label>
              <Input
                id="scale-max-files"
                aria-label="Scale max files per wave"
                type="number"
                min={2}
                max={15}
                value={maxFilesPerWave}
                onChange={(e) =>
                  setMaxFilesPerWave(
                    Math.min(15, Math.max(2, Number(e.target.value) || 2)),
                  )
                }
                className="font-mono"
              />
            </div>

            <div className="flex items-end pb-1">
              <label className="flex items-center gap-2 text-xs text-[var(--fg-primary)] cursor-pointer">
                <input
                  type="checkbox"
                  data-testid="parallel-domains-toggle"
                  checked={enableParallelDomains}
                  onChange={(e) => setEnableParallelDomains(e.target.checked)}
                  className="h-3.5 w-3.5 accent-indigo-600"
                />
                Parallel Domain Waves
              </label>
            </div>

            <div>
              <label
                htmlFor="scale-parallel-concurrency"
                className="mb-1 block text-[11px] font-medium text-[var(--fg-secondary)]"
              >
                Parallel Concurrency (1–4)
              </label>
              <Input
                id="scale-parallel-concurrency"
                aria-label="Parallel domain concurrency"
                type="number"
                min={1}
                max={4}
                disabled={!enableParallelDomains}
                value={maxParallelDomains}
                onChange={(e) =>
                  setMaxParallelDomains(
                    Math.min(4, Math.max(1, Number(e.target.value) || 1)),
                  )
                }
                className="font-mono"
              />
            </div>
          </div>
        </section>

        {/* Section 3: Hybrid Provider, Privacy & Budget */}
        <section className="space-y-2">
          <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[var(--fg-secondary)]">
            <Sparkles className="h-3.5 w-3.5 text-indigo-500" />
            3. Per-Run Hybrid Provider & Privacy Guard
          </h3>
          <ProviderPrivacyBar
            providers={providers}
            routing={routing}
            clearance={clearance}
            tenantId={tenantId}
            currentSpendUsd={0}
            onUpdateRouting={onUpdateRouting}
            onChangeClearance={onChangeClearance}
            compact
          />
        </section>
      </div>

      {/* Footer */}
      <div className="flex items-center justify-between border-t border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-5 py-3">
        <div className="flex items-center gap-2 text-[11px] text-[var(--fg-muted)]">
          <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500" />
          Offline two-stage Docker sandbox + per-wave HITL checkpointing enabled
        </div>
        <div className="flex items-center gap-2">
          {onClose && (
            <Button type="button" variant="outline" onClick={onClose}>
              Cancel
            </Button>
          )}
          <Button
            type="submit"
            variant="primary"
            disabled={launching}
            data-testid="launch-migration-btn"
          >
            <Play className="h-3.5 w-3.5" />
            {launching ? "Planning Waves..." : "Launch Wave Migration"}
          </Button>
        </div>
      </div>
    </form>
  );
}

export function MigrationWizardModal(props: MigrationWizardProps) {
  return (
    <Dialog.Root open={props.open} onOpenChange={props.onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/60 backdrop-blur-[2px]" />
        <Dialog.Content
          aria-describedby="wizard-description"
          className="fixed top-1/2 left-1/2 z-50 w-[min(920px,94vw)] -translate-x-1/2 -translate-y-1/2 overflow-hidden rounded-xl border border-[var(--border-strong)] bg-[var(--bg-surface)] shadow-2xl focus:outline-none"
        >
          <div className="flex items-center justify-between border-b border-[var(--border-subtle)] px-5 py-3.5">
            <div>
              <Dialog.Title className="text-sm font-semibold text-[var(--fg-primary)]">
                Migration Configurator Wizard
              </Dialog.Title>
              <Dialog.Description
                id="wizard-description"
                className="text-xs text-[var(--fg-muted)]"
              >
                Select a repository source, migration blueprint, frontend stack
                options, and hybrid LLM routing.
              </Dialog.Description>
            </div>
            <Dialog.Close asChild>
              <Button variant="ghost" size="icon" aria-label="Close wizard">
                <X className="h-4 w-4" />
              </Button>
            </Dialog.Close>
          </div>

          <MigrationWizardForm
            {...props}
            onClose={() => props.onOpenChange(false)}
          />
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
