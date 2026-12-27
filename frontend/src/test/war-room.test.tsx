import * as React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { parseUnifiedDiff } from "@/components/code-diff-viewer";
import { HitlApprovalBar } from "@/components/hitl-approval-bar";
import { MigrationWizardForm } from "@/components/migration-wizard";
import { ProviderPrivacyBar } from "@/components/provider-privacy-bar";
import { ScreenshotComparator } from "@/components/screenshot-comparator";
import { WarRoomStudio } from "@/components/war-room-studio";
import {
  getWaveStatusStyles,
  WaveNodeCard,
} from "@/components/wave-dag-canvas";
import { parseAguiEvent } from "@/lib/agui-events";
import {
  mapBackendMigrationRun,
  mapBackendProvider,
} from "@/lib/api-client";
import type { DependencyWave, MigrationSpec, WaveStatus } from "@/lib/api-types";
import {
  DEFAULT_PROVIDERS,
  DEMO_RUN_TRACK_B,
  DEMO_SCENARIOS,
} from "@/lib/demo-data";
import { resolveEffectiveRouting } from "@/store/war-room-store";

describe("MigrationWizardForm", () => {
  it("supports bundled scenarios, Track B architecture options, and launches typed MigrationSpec", async () => {
    const user = userEvent.setup();
    const onLaunch = vi.fn<(spec: MigrationSpec) => Promise<void>>(
      async () => {},
    );

    render(
      <MigrationWizardForm
        scenarios={DEMO_SCENARIOS}
        providers={DEFAULT_PROVIDERS}
        routing={{
          fast_provider: "ollama",
          fast_model: "qwen2.5:7b",
          coding_provider: "anthropic",
          coding_model: "claude-sonnet-4-20250514",
          max_run_budget_usd: 2.0,
          allow_cloud_override_on_restricted: false,
        }}
        clearance="public"
        tenantId="platform-eng"
        backendOnline={false}
        onUpdateRouting={vi.fn()}
        onChangeClearance={vi.fn()}
        onLaunch={onLaunch}
      />,
    );

    // Track A and Track B grouped demo scenarios are visible
    expect(screen.getByTestId("scenario-card-scenario-01")).toBeInTheDocument();
    expect(screen.getByTestId("scenario-card-scenario-08")).toBeInTheDocument();
    expect(screen.getByTestId("scenario-card-scenario-10")).toBeInTheDocument();

    // Switch Track B framework to Next.js App Router, styling to CSS Modules, state to Zustand, output dir, cutover off
    await user.selectOptions(screen.getByLabelText("Target framework"), "nextjs_app");
    await user.selectOptions(screen.getByLabelText("Target language"), "ts");
    await user.selectOptions(screen.getByLabelText("Styling strategy"), "css_modules");
    await user.selectOptions(screen.getByLabelText("State library"), "zustand");

    const outDirInput = screen.getByLabelText("Side-by-side output dir");
    await user.clear(outDirInput);
    await user.type(outDirInput, "web-next");

    const cutoverToggle = screen.getByTestId("cutover-wave-toggle");
    await user.click(cutoverToggle);

    // Large-Repo Scale Controls + Strangler-Fig Proxy Rollout
    await user.click(screen.getByTestId("strangler-fig-proxy-toggle"));
    await user.selectOptions(screen.getByLabelText("HITL Mode"), "per_milestone");
    const maxFilesInput = screen.getByLabelText("Scale max files per wave");
    fireEvent.change(maxFilesInput, { target: { value: "8" } });
    await user.click(screen.getByTestId("parallel-domains-toggle"));
    const concurrencyInput = screen.getByLabelText("Parallel domain concurrency");
    fireEvent.change(concurrencyInput, { target: { value: "4" } });

    // Submit wizard
    await user.click(screen.getByTestId("launch-migration-btn"));

    await waitFor(() => expect(onLaunch).toHaveBeenCalledTimes(1));
    const emittedSpec = onLaunch.mock.calls[0][0];
    expect(emittedSpec.target.source_type).toBe("demo_scenario");
    expect(emittedSpec.max_files_per_wave).toBe(8);
    expect(emittedSpec.blueprint.track).toBe("framework_modernization");
    expect(emittedSpec.blueprint.hitl_mode).toBe("per_milestone");
    expect(emittedSpec.blueprint.enable_parallel_domains).toBe(true);
    expect(emittedSpec.blueprint.max_parallel_domains).toBe(4);
    expect(emittedSpec.blueprint.frontend_options).toEqual({
      framework: "nextjs_app",
      language: "ts",
      styling: "css_modules",
      state_lib: "zustand",
      output_dir: "web-next",
      include_cutover_wave: false,
      strangler_fig_proxy: true,
    });
  });

  it("supports Custom Migration Mode and Git Clone URL source", async () => {
    const user = userEvent.setup();
    const onLaunch = vi.fn<(spec: MigrationSpec) => Promise<void>>(
      async () => {},
    );

    render(
      <MigrationWizardForm
        scenarios={DEMO_SCENARIOS}
        providers={DEFAULT_PROVIDERS}
        routing={{
          fast_provider: "ollama",
          fast_model: "qwen2.5:7b",
          coding_provider: "ollama",
          coding_model: "qwen2.5-coder:14b",
          max_run_budget_usd: null,
          allow_cloud_override_on_restricted: false,
        }}
        clearance="internal"
        tenantId="platform-eng"
        backendOnline={false}
        onUpdateRouting={vi.fn()}
        onChangeClearance={vi.fn()}
        onLaunch={onLaunch}
      />,
    );

    await user.click(screen.getByTestId("source-tab-git_url"));
    const gitInput = screen.getByLabelText("Remote Git Clone URL");
    await user.clear(gitInput);
    await user.type(gitInput, "https://github.com/acme/legacy-ui.git");

    await user.click(screen.getByTestId("track-option-custom"));
    const notesInput = screen.getByLabelText("Custom Migration Instructions");
    await user.type(notesInput, "Migrate legacy REST client to typed fetch wrapper.");

    await user.click(screen.getByTestId("launch-migration-btn"));

    await waitFor(() => expect(onLaunch).toHaveBeenCalledTimes(1));
    const spec = onLaunch.mock.calls[0][0];
    expect(spec.target.source_type).toBe("git_url");
    expect(spec.target.git_url).toBe("https://github.com/acme/legacy-ui.git");
    expect(spec.blueprint.track).toBe("custom");
    expect(spec.blueprint.custom_instructions).toContain("typed fetch wrapper");
  });
});

describe("ProviderPrivacyBar & Restricted Clearance Guard", () => {
  it("shows provider availability badges, hybrid mode, and enforces Local Ollama fallback on restricted clearance", async () => {
    const user = userEvent.setup();
    const onChangeClearance = vi.fn();

    const { rerender } = render(
      <ProviderPrivacyBar
        providers={DEFAULT_PROVIDERS}
        routing={{
          fast_provider: "ollama",
          fast_model: "qwen2.5:7b",
          coding_provider: "anthropic",
          coding_model: "claude-sonnet-4-20250514",
          max_run_budget_usd: 2.5,
          allow_cloud_override_on_restricted: false,
        }}
        clearance="public"
        tenantId="platform-eng"
        currentSpendUsd={0.29}
        onUpdateRouting={vi.fn()}
        onChangeClearance={onChangeClearance}
      />,
    );

    expect(screen.getByTestId("provider-badge-ollama")).toBeInTheDocument();
    expect(screen.getByTestId("provider-badge-anthropic")).toBeInTheDocument();
    expect(screen.getByTestId("provider-badge-openai")).toBeInTheDocument();
    expect(screen.getByTestId("hybrid-mode-badge")).toBeInTheDocument();
    expect(
      screen.queryByTestId("restricted-clearance-notice"),
    ).not.toBeInTheDocument();

    // Switch to restricted clearance
    await user.selectOptions(
      screen.getByLabelText("Persona clearance level"),
      "restricted",
    );
    expect(onChangeClearance).toHaveBeenCalledWith("restricted");

    rerender(
      <ProviderPrivacyBar
        providers={DEFAULT_PROVIDERS}
        routing={{
          fast_provider: "ollama",
          fast_model: "qwen2.5:7b",
          coding_provider: "anthropic",
          coding_model: "claude-sonnet-4-20250514",
          max_run_budget_usd: 2.5,
          allow_cloud_override_on_restricted: false,
        }}
        clearance="restricted"
        tenantId="platform-eng"
        currentSpendUsd={0.29}
        onUpdateRouting={vi.fn()}
        onChangeClearance={onChangeClearance}
      />,
    );

    const notice = screen.getByTestId("restricted-clearance-notice");
    expect(notice).toBeInTheDocument();
    expect(notice).toHaveTextContent(/Local Ollama/i);
    expect(notice).toHaveTextContent(/anthropic/i);

    const resolved = resolveEffectiveRouting(
      {
        fast_provider: "openai",
        fast_model: "gpt-4o-mini",
        coding_provider: "anthropic",
        coding_model: "claude-sonnet-4-20250514",
        max_run_budget_usd: 2.5,
        allow_cloud_override_on_restricted: false,
      },
      "restricted",
    );
    expect(resolved.restrictedFallbackApplied).toBe(true);
    expect(resolved.effective.fast_provider).toBe("ollama");
    expect(resolved.effective.coding_provider).toBe("ollama");
  });
});

describe("WaveNodeCard status rendering & SCC badges", () => {
  const statuses: Array<{ status: WaveStatus; expectedBorder: string }> = [
    { status: "pending", expectedBorder: "border-zinc" },
    { status: "migrating", expectedBorder: "border-amber" },
    { status: "verified", expectedBorder: "border-emerald" },
    { status: "awaiting_hitl", expectedBorder: "border-indigo" },
    { status: "degraded", expectedBorder: "border-rose" },
    { status: "rejected", expectedBorder: "border-rose" },
  ];

  it("maps every wave status to its semantic color and renders SCC badge + click sync", async () => {
    const user = userEvent.setup();
    for (const item of statuses) {
      const style = getWaveStatusStyles(item.status);
      expect(style.borderClass).toContain(item.expectedBorder);
    }

    const onSelect = vi.fn();
    const sccWave: DependencyWave = {
      ...DEMO_RUN_TRACK_B.waves[1],
      status: "awaiting_hitl",
      is_milestone: true,
    };

    render(
      <WaveNodeCard wave={sccWave} selected={true} onSelect={onSelect} />,
    );

    const card = screen.getByTestId(`wave-node-${sccWave.wave_index}`);
    expect(card).toHaveAttribute("data-wave-status", "awaiting_hitl");
    expect(
      screen.getByTestId(`wave-scc-badge-${sccWave.wave_index}`),
    ).toHaveTextContent("SCC ×1");
    expect(
      screen.getByTestId(`wave-domain-badge-${sccWave.wave_index}`),
    ).toHaveTextContent("checkout");
    expect(
      screen.getByTestId(`wave-milestone-badge-${sccWave.wave_index}`),
    ).toHaveTextContent("Milestone");
    expect(
      screen.getByTestId(`wave-parallel-badge-${sccWave.wave_index}`),
    ).toHaveTextContent("Parallel #1");

    await user.click(card);
    expect(onSelect).toHaveBeenCalledWith(sccWave.wave_index);
  });
});

describe("ScreenshotComparator", () => {
  it("toggles desktop/mobile viewports and displays advisory visual-diff score & Playwright parity", async () => {
    const user = userEvent.setup();
    const wave3 = DEMO_RUN_TRACK_B.waves[2];

    render(
      <ScreenshotComparator
        migrationId={DEMO_RUN_TRACK_B.migration_id}
        wave={wave3}
      />,
    );

    expect(screen.getByTestId("playwright-parity-badge")).toHaveTextContent(
      "Playwright E2E PASS",
    );
    expect(screen.getByTestId("visual-diff-score-badge")).toHaveTextContent(
      "1.8%",
    );
    expect(screen.getByTestId("legacy-screenshot-img")).toBeInTheDocument();
    expect(screen.getByTestId("migrated-screenshot-img")).toBeInTheDocument();

    await user.click(screen.getByTestId("viewport-mobile-btn"));
    expect(screen.getByTestId("visual-diff-score-badge")).toHaveTextContent(
      "2.4%",
    );
  });
});

describe("HitlApprovalBar", () => {
  it("dispatches Approve, Revise with notes, and Rollback/Reject decisions", async () => {
    const user = userEvent.setup();
    const onDecision = vi.fn(async () => {});
    const wave3 = DEMO_RUN_TRACK_B.waves[2];

    render(
      <HitlApprovalBar
        wave={wave3}
        submitting={false}
        lastIdempotencyKey={null}
        onDecision={onDecision}
      />,
    );

    await user.click(screen.getByTestId("hitl-approve-btn"));
    expect(onDecision).toHaveBeenCalledWith(3, "approve", null);

    await user.click(screen.getByTestId("hitl-revise-btn"));
    const notesInput = screen.getByTestId("hitl-reviewer-notes-input");
    fireEvent.change(notesInput, {
      target: { value: "Extract ProductPrice subcomponent" },
    });
    await user.click(screen.getByTestId("hitl-submit-notes-btn"));
    expect(onDecision).toHaveBeenCalledWith(
      3,
      "revise",
      "Extract ProductPrice subcomponent",
    );

    await user.click(screen.getByTestId("hitl-reject-btn"));
    await user.click(screen.getByTestId("hitl-submit-notes-btn"));
    expect(onDecision).toHaveBeenCalledWith(3, "reject", null);
  });
});

describe("AG-UI Zod v4 parser & Unified Diff parser", () => {
  it("validates AG-UI events strictly and rejects malformed payloads", () => {
    const valid = parseAguiEvent({
      id: "e-1",
      type: "COST_UPDATE",
      timestamp: "2026-12-27T14:20:00Z",
      run_id: "run-1",
      wave_index: 1,
      provider: "anthropic",
      model: "claude-sonnet-4-20250514",
      role: "coding",
      input_tokens: 1200,
      output_tokens: 400,
      delta_usd: 0.02,
      cumulative_usd: 0.05,
    });
    expect(valid?.type).toBe("COST_UPDATE");

    const invalid = parseAguiEvent({
      id: "e-bad",
      type: "COST_UPDATE",
      delta_usd: -5,
    });
    expect(invalid).toBeNull();
  });

  it("parses unified git diff into split old/new rows", () => {
    const files = parseUnifiedDiff(
      DEMO_RUN_TRACK_B.waves[2].verification?.git_diff ?? "",
    );
    expect(files).toHaveLength(1);
    expect(files[0].oldPath).toBe("products.html");
    expect(files[0].newPath).toBe("modernized/src/components/ProductCard.tsx");
    expect(files[0].additions).toBeGreaterThan(10);
    expect(files[0].deletions).toBeGreaterThan(3);
  });
});

describe("WarRoomStudio full workspace integration", () => {
  it("renders workspace, switches inspector tabs, toggles restricted guard, and opens wizard", async () => {
    const user = userEvent.setup();
    render(<WarRoomStudio />);

    expect(screen.getByText("MigrateForge")).toBeInTheDocument();
    expect(screen.getByTestId("provider-privacy-bar")).toBeInTheDocument();
    expect(screen.getByTestId("agui-stream-pane")).toBeInTheDocument();
    expect(screen.getByTestId("wave-dag-canvas")).toBeInTheDocument();
    expect(screen.getByTestId("dag-scale-summary-chip")).toHaveTextContent(
      "2 vendor libs skipped",
    );
    expect(screen.getByTestId("dag-scale-summary-chip")).toHaveTextContent(
      "2 shared HTML fragments",
    );
    expect(screen.getByTestId("code-diff-viewer")).toBeInTheDocument();

    // Switch to Screenshots tab
    await user.click(screen.getByTestId("inspector-tab-screenshots"));
    expect(screen.getByTestId("screenshot-comparator")).toBeInTheDocument();

    // Switch to Deprecation / DOM Hits tab
    await user.click(screen.getByTestId("inspector-tab-hits"));
    expect(screen.getByTestId("deprecation-hits-table")).toBeInTheDocument();

    // Switch to Metrics & Cost tab
    await user.click(screen.getByTestId("inspector-tab-metrics"));
    expect(screen.getByTestId("metrics-cost-charts")).toBeInTheDocument();

    // Switch to inline Configurator start view
    await user.click(screen.getByTestId("start-wizard-view-btn"));
    expect(screen.getByTestId("migration-wizard-form")).toBeInTheDocument();
  });
});

describe("OpenAPI backend contract adapters", () => {
  it("maps OpenAPI ProviderAvailability and MigrationRunResponse into studio models", () => {
    const provider = mapBackendProvider({
      provider: "anthropic",
      display_name: "Anthropic Claude",
      configured: true,
      is_local: false,
      notes: "Server-side configured",
      default_fast_model: "claude-3-5-haiku-latest",
      default_coding_model: "claude-sonnet-4-20250514",
      models: ["claude-3-5-haiku-latest", "claude-sonnet-4-20250514"],
      pricing_per_1m_tokens: {
        "claude-sonnet-4-20250514": {
          input_per_1m_usd: 3,
          output_per_1m_usd: 15,
          cached_input_per_1m_usd: 0.3,
        },
      },
      prompt_caching_mode: "anthropic_ephemeral_cache",
    });
    expect(provider.available).toBe(true);
    expect(provider.models).toHaveLength(2);
    expect(provider.models[1].output_cost_per_1m_usd).toBe(15);

    const run = mapBackendMigrationRun({
      migration_id: "mig-123",
      tenant_id: "platform-eng",
      clearance: "restricted",
      status: "awaiting_hitl",
      total_cost_usd: 0,
      pii_redactions_count: 1,
      prompt_injections_flagged: 1,
      current_wave_index: 1,
      detected_vendor_libs: ["jquery", "lodash"],
      shared_fragments: [
        {
          fragment_id: "frag-1",
          tag: "header",
          occurrence_count: 120,
          files: ["index.html", "about.html"],
        },
      ],
      effective_providers: {
        fast_provider: "ollama",
        fast_model: "qwen2.5:7b",
        coding_provider: "ollama",
        coding_model: "qwen2.5-coder:14b",
        fallback_applied: true,
        fallback_reason: "restricted clearance",
      },
      spec: {
        migration_id: "mig-123",
        max_files_per_wave: 8,
        strict_typecheck: true,
        target: {
          source_type: "demo_scenario",
          scenario_id: "scenario/07-security-rls-pii-cloud-guard",
          base_ref: "HEAD",
        },
        blueprint: {
          track: "in_place_upgrade",
          preset_id: "pydantic-v1-to-v2",
          hitl_mode: "per_milestone",
          enable_parallel_domains: true,
          max_parallel_domains: 3,
        },
      },
      waves: [
        {
          wave_index: 1,
          title: "Restricted Models",
          wave_kind: "in_place",
          status: "awaiting_hitl",
          domain_id: "auth",
          parallel_group: 2,
          is_milestone: true,
          scoped_routes: ["/login"],
          files: ["shared/schemas.py"],
          depends_on_waves: [],
          scc_groups: [],
          deprecation_hits: [],
        },
      ],
      verifications: [
        {
          wave_index: 1,
          track: "in_place_upgrade",
          attempt_count: 1,
          baseline_checked: true,
          remaining_ast_violations: 0,
          static_checks_passed: true,
          tests_passed: true,
          no_new_suppressions: true,
          wave_cost_usd: 0,
          git_diff: "--- a/shared/schemas.py\n+++ b/shared/schemas.py",
          degraded_mode: false,
          screenshot_pairs: [
            {
              route: "/",
              viewport: "desktop",
              legacy_image_url: "/api/migrations/mig-123/artifacts/legacy.png",
              migrated_image_url: "/api/migrations/mig-123/artifacts/migrated.png",
              visual_diff_score: 0.02,
            },
          ],
        },
      ],
    });
    expect(run.restricted_fallback_applied).toBe(true);
    expect(run.detected_vendor_libs).toEqual(["jquery", "lodash"]);
    expect(run.shared_fragments).toHaveLength(1);
    expect(run.waves[0].domain_id).toBe("auth");
    expect(run.waves[0].is_milestone).toBe(true);
    expect(run.waves[0].parallel_group).toBe(2);
    expect(run.waves[0].verification?.screenshot_pairs[0].legacy_url).toBe(
      "/api/migrations/mig-123/artifacts/legacy.png",
    );
  });
});
