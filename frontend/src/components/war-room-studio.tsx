"use client";

import * as React from "react";
import {
  BarChart3,
  Command as CommandIcon,
  Eye,
  FileCode2,
  GitFork,
  Moon,
  Plus,
  Sliders,
  Sun,
  Table2,
  Workflow,
} from "lucide-react";
import { useTheme } from "next-themes";
import { Panel, PanelGroup, PanelResizeHandle } from "react-resizable-panels";
import { toast } from "sonner";
import { AguiStreamPane } from "@/components/agui-stream-pane";
import { CodeDiffViewer } from "@/components/code-diff-viewer";
import { CommandPalette } from "@/components/command-palette";
import { DeprecationHitsTable } from "@/components/deprecation-hits-table";
import { HitlApprovalBar } from "@/components/hitl-approval-bar";
import { MetricsCostCharts } from "@/components/metrics-cost-charts";
import {
  MigrationWizardForm,
  MigrationWizardModal,
} from "@/components/migration-wizard";
import { ProviderPrivacyBar } from "@/components/provider-privacy-bar";
import { ScreenshotComparator } from "@/components/screenshot-comparator";
import { Badge, Button } from "@/components/ui/primitives";
import { WaveDagCanvas } from "@/components/wave-dag-canvas";
import { subscribeMigrationStream } from "@/lib/api-client";
import type { ApprovalAction, MigrationSpec } from "@/lib/api-types";
import { type InspectorTab, useWarRoomStore } from "@/store/war-room-store";
import { cn } from "@/lib/utils";

export function WarRoomStudio() {
  const { theme, setTheme } = useTheme();
  const [mounted, setMounted] = React.useState(false);
  const [workspaceView, setWorkspaceView] = React.useState<
    "war_room" | "wizard_start"
  >("war_room");

  const {
    providers,
    scenarios,
    backendOnline,
    runs,
    activeRunId,
    selectedWaveIndex,
    activeInspectorTab,
    eventsByRun,
    streamMode,
    persona,
    routing,
    wizardOpen,
    commandPaletteOpen,
    submittingDecision,
    lastIdempotencyKey,
    bootstrap,
    selectRun,
    selectWave,
    setInspectorTab,
    setPersona,
    updateRouting,
    setWizardOpen,
    setCommandPaletteOpen,
    setStreamMode,
    appendEvent,
    launchMigration,
    decideWave,
  } = useWarRoomStore();

  React.useEffect(() => {
    setMounted(true);
    void bootstrap();
  }, [bootstrap]);

  const activeRun =
    runs.find((r) => r.migration_id === activeRunId) ?? runs[0];
  const selectedWave =
    activeRun.waves.find((w) => w.wave_index === selectedWaveIndex) ??
    activeRun.waves[0];
  const activeEvents = eventsByRun[activeRun.migration_id] ?? [];

  // Subscribe to AG-UI SSE stream when backend is online
  React.useEffect(() => {
    if (!backendOnline) return;
    const unsubscribe = subscribeMigrationStream(activeRun.migration_id, {
      onOpen: () => setStreamMode("live"),
      onEvent: (evt) => appendEvent(activeRun.migration_id, evt),
      onError: () => setStreamMode("demo"),
    });
    return unsubscribe;
  }, [backendOnline, activeRun.migration_id, appendEvent, setStreamMode]);

  const handleLaunch = async (spec: MigrationSpec) => {
    const result = await launchMigration(spec);
    setWorkspaceView("war_room");
    toast.success(
      result.mode === "live"
        ? `Started migration ${result.run.migration_id}`
        : `Launched ${result.run.title} (offline studio mode)`,
    );
  };

  const handleWaveDecision = async (
    waveIndex: number,
    action: ApprovalAction,
    reviewerNotes: string | null,
  ) => {
    const res = await decideWave(waveIndex, action, reviewerNotes);
    if (action === "approve") {
      toast.success(`Wave ${waveIndex} approved`, {
        description: `Idempotency-Key: ${res.idempotencyKey}`,
      });
    } else if (action === "revise") {
      toast.info(`Wave ${waveIndex} returned for revision`);
    } else {
      toast.warning(`Wave ${waveIndex} rolled back & rejected`);
    }
  };

  const screenshotCount =
    selectedWave?.verification?.screenshot_pairs?.length ?? 0;
  const totalHitsCount = activeRun.waves.reduce(
    (sum, w) => sum + w.deprecation_hits.length,
    0,
  );

  const trackLabel =
    activeRun.spec.blueprint.track === "framework_modernization"
      ? "Track B · Frontend Modernization"
      : activeRun.spec.blueprint.track === "custom"
        ? "Custom Migration"
        : "Track A · In-Place Upgrade";

  return (
    <div className="flex h-screen w-screen flex-col overflow-hidden bg-[var(--bg-canvas)] text-[var(--fg-primary)]">
      {/* Studio Top Bar */}
      <header className="flex h-12 shrink-0 items-center justify-between border-b border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3">
        <div className="flex items-center gap-3 min-w-0">
          <div className="flex items-center gap-2 shrink-0">
            <div className="flex h-7 w-7 items-center justify-center rounded-md bg-indigo-600 text-white shadow-xs">
              <GitFork className="h-4 w-4" />
            </div>
            <div className="leading-tight">
              <div className="text-xs font-bold tracking-tight">
                MigrateForge
              </div>
              <div className="text-[10px] text-[var(--fg-muted)]">
                Migration War-Room Studio
              </div>
            </div>
          </div>

          <span className="h-5 w-px bg-[var(--border-subtle)]" />

          <div className="flex items-center gap-2 min-w-0">
            <span className="truncate text-xs font-medium text-[var(--fg-primary)]">
              {activeRun.title}
            </span>
            <Badge variant="indigo" className="hidden sm:inline-flex">
              {trackLabel}
            </Badge>
            <Badge
              variant={backendOnline ? "emerald" : "neutral"}
              className="hidden md:inline-flex"
            >
              {backendOnline ? "API Connected" : "Offline Studio Mode"}
            </Badge>
          </div>
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          {/* Start View / War-Room View Switcher */}
          <div className="hidden rounded-md border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-0.5 sm:inline-flex">
            <button
              type="button"
              onClick={() => setWorkspaceView("war_room")}
              className={cn(
                "inline-flex items-center gap-1 rounded px-2 py-1 text-[11px] font-medium cursor-pointer",
                workspaceView === "war_room"
                  ? "bg-[var(--bg-surface)] text-[var(--fg-primary)] shadow-2xs"
                  : "text-[var(--fg-muted)] hover:text-[var(--fg-primary)]",
              )}
            >
              <Workflow className="h-3 w-3" />
              War-Room
            </button>
            <button
              type="button"
              onClick={() => setWorkspaceView("wizard_start")}
              data-testid="start-wizard-view-btn"
              className={cn(
                "inline-flex items-center gap-1 rounded px-2 py-1 text-[11px] font-medium cursor-pointer",
                workspaceView === "wizard_start"
                  ? "bg-[var(--bg-surface)] text-[var(--fg-primary)] shadow-2xs"
                  : "text-[var(--fg-muted)] hover:text-[var(--fg-primary)]",
              )}
            >
              <Sliders className="h-3 w-3" />
              Configurator
            </button>
          </div>

          <Button
            type="button"
            variant="primary"
            size="sm"
            data-testid="open-wizard-modal-btn"
            onClick={() => setWizardOpen(true)}
          >
            <Plus className="h-3.5 w-3.5" />
            New Migration
          </Button>

          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => setCommandPaletteOpen(true)}
            aria-label="Open command palette"
            className="hidden md:inline-flex"
          >
            <CommandIcon className="h-3 w-3" />
            <span className="font-mono text-[10px]">⌘K</span>
          </Button>

          <Button
            type="button"
            variant="ghost"
            size="icon"
            aria-label="Toggle color theme"
            onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
          >
            {mounted && theme === "light" ? (
              <Moon className="h-4 w-4" />
            ) : (
              <Sun className="h-4 w-4" />
            )}
          </Button>
        </div>
      </header>

      {/* Per-Run Hybrid Provider & Privacy/Budget Bar */}
      <ProviderPrivacyBar
        providers={providers}
        routing={routing}
        clearance={persona.clearance}
        tenantId={persona.tenant_id}
        currentSpendUsd={activeRun.total_cost_usd}
        onUpdateRouting={updateRouting}
        onChangeClearance={(c) => setPersona({ clearance: c })}
      />

      {/* Main Content Area */}
      {workspaceView === "wizard_start" ? (
        <main className="flex flex-1 items-start justify-center overflow-y-auto p-6">
          <div className="w-full max-w-4xl overflow-hidden rounded-xl border border-[var(--border-strong)] bg-[var(--bg-surface)] shadow-lg">
            <div className="border-b border-[var(--border-subtle)] px-5 py-3.5">
              <h1 className="text-sm font-semibold text-[var(--fg-primary)]">
                Migration Configurator Studio
              </h1>
              <p className="text-xs text-[var(--fg-muted)]">
                Configure a bundled demo scenario, local repository, or Git URL
                and launch a wave-ordered migration.
              </p>
            </div>
            <MigrationWizardForm
              scenarios={scenarios}
              providers={providers}
              routing={routing}
              clearance={persona.clearance}
              tenantId={persona.tenant_id}
              backendOnline={backendOnline}
              onUpdateRouting={updateRouting}
              onChangeClearance={(c) => setPersona({ clearance: c })}
              onLaunch={handleLaunch}
            />
          </div>
        </main>
      ) : (
        <main className="flex-1 overflow-hidden">
          <PanelGroup direction="horizontal" autoSaveId="migrateforge-main">
            {/* Left Pane: AG-UI Live Stream & Timeline */}
            <Panel defaultSize={27} minSize={18} maxSize={42}>
              <AguiStreamPane
                runs={runs}
                activeRun={activeRun}
                events={activeEvents}
                streamMode={streamMode}
                onSelectRun={selectRun}
                onSelectWave={selectWave}
              />
            </Panel>

            <PanelResizeHandle className="w-1 bg-[var(--border-subtle)] transition-colors hover:bg-indigo-500/60" />

            {/* Right Workspace: Top Wave DAG + Bottom Tabbed Inspector & HITL Bar */}
            <Panel defaultSize={73} minSize={45}>
              <PanelGroup
                direction="vertical"
                autoSaveId="migrateforge-right-split"
              >
                {/* Wave DAG Canvas */}
                <Panel defaultSize={40} minSize={22}>
                  <WaveDagCanvas
                    waves={activeRun.waves}
                    selectedWaveIndex={selectedWave.wave_index}
                    onSelectWave={selectWave}
                    detectedVendorLibs={activeRun.detected_vendor_libs}
                    sharedFragments={activeRun.shared_fragments}
                  />
                </Panel>

                <PanelResizeHandle className="h-1 bg-[var(--border-subtle)] transition-colors hover:bg-indigo-500/60" />

                {/* Tabbed Inspector + Per-Wave HITL Bar */}
                <Panel defaultSize={60} minSize={28}>
                  <div className="flex h-full flex-col bg-[var(--bg-surface)]">
                    {/* Inspector Tab Strip */}
                    <div
                      role="tablist"
                      aria-label="Wave Inspector Tabs"
                      className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] px-3 py-1.5"
                    >
                      <div className="flex items-center gap-1">
                        {(
                          [
                            {
                              id: "diff",
                              label: "Code Diff",
                              icon: FileCode2,
                              badge: selectedWave.files.length,
                            },
                            {
                              id: "screenshots",
                              label: "Screenshots",
                              icon: Eye,
                              badge: screenshotCount > 0 ? screenshotCount : null,
                            },
                            {
                              id: "hits",
                              label: "Deprecation / DOM Hits",
                              icon: Table2,
                              badge: totalHitsCount,
                            },
                            {
                              id: "metrics",
                              label: "Metrics & Cost",
                              icon: BarChart3,
                              badge: null,
                            },
                          ] as const
                        ).map((tab) => {
                          const isActive = activeInspectorTab === tab.id;
                          return (
                            <button
                              key={tab.id}
                              type="button"
                              role="tab"
                              aria-selected={isActive}
                              data-testid={`inspector-tab-${tab.id}`}
                              onClick={() =>
                                setInspectorTab(tab.id as InspectorTab)
                              }
                              className={cn(
                                "inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium transition-colors cursor-pointer",
                                isActive
                                  ? "bg-zinc-900 text-zinc-50 dark:bg-zinc-100 dark:text-zinc-950"
                                  : "text-[var(--fg-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--fg-primary)]",
                              )}
                            >
                              <tab.icon className="h-3.5 w-3.5" />
                              {tab.label}
                              {tab.badge !== null && (
                                <span
                                  className={cn(
                                    "rounded px-1 text-[10px] tabular-nums",
                                    isActive
                                      ? "bg-white/20 dark:bg-black/15"
                                      : "bg-[var(--bg-elevated)] text-[var(--fg-muted)]",
                                  )}
                                >
                                  {tab.badge}
                                </span>
                              )}
                            </button>
                          );
                        })}
                      </div>

                      <div className="flex items-center gap-2 text-[11px] text-[var(--fg-muted)]">
                        <span>
                          Inspecting{" "}
                          <strong className="font-mono text-[var(--fg-primary)]">
                            Wave {selectedWave.wave_index}
                          </strong>
                          : {selectedWave.title}
                        </span>
                      </div>
                    </div>

                    {/* Active Inspector Tab Content */}
                    <div className="flex-1 overflow-hidden">
                      {activeInspectorTab === "diff" && (
                        <CodeDiffViewer wave={selectedWave} />
                      )}
                      {activeInspectorTab === "screenshots" && (
                        <ScreenshotComparator
                          migrationId={activeRun.migration_id}
                          wave={selectedWave}
                        />
                      )}
                      {activeInspectorTab === "hits" && (
                        <DeprecationHitsTable
                          run={activeRun}
                          selectedWaveIndex={selectedWave.wave_index}
                        />
                      )}
                      {activeInspectorTab === "metrics" && (
                        <MetricsCostCharts run={activeRun} />
                      )}
                    </div>

                    {/* Per-Wave HITL Approval Bar */}
                    <HitlApprovalBar
                      wave={selectedWave}
                      submitting={submittingDecision}
                      lastIdempotencyKey={lastIdempotencyKey}
                      onDecision={handleWaveDecision}
                    />
                  </div>
                </Panel>
              </PanelGroup>
            </Panel>
          </PanelGroup>
        </main>
      )}

      {/* Migration Wizard Modal */}
      <MigrationWizardModal
        open={wizardOpen}
        onOpenChange={setWizardOpen}
        scenarios={scenarios}
        providers={providers}
        routing={routing}
        clearance={persona.clearance}
        tenantId={persona.tenant_id}
        backendOnline={backendOnline}
        onUpdateRouting={updateRouting}
        onChangeClearance={(c) => setPersona({ clearance: c })}
        onLaunch={handleLaunch}
      />

      {/* ⌘K Command Palette */}
      <CommandPalette
        open={commandPaletteOpen}
        onOpenChange={setCommandPaletteOpen}
        runs={runs}
        activeRun={activeRun}
        onSelectRun={selectRun}
        onSelectWave={selectWave}
        onSetInspectorTab={setInspectorTab}
        onOpenWizard={() => setWizardOpen(true)}
      />
    </div>
  );
}
