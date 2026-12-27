"use client";

import * as React from "react";
import { Command } from "cmdk";
import {
  BarChart3,
  Eye,
  FileCode2,
  GitBranch,
  Moon,
  Plus,
  Sun,
  Table2,
} from "lucide-react";
import { useTheme } from "next-themes";
import type { MigrationRunDetail } from "@/lib/api-types";
import type { InspectorTab } from "@/store/war-room-store";

export interface CommandPaletteProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  runs: MigrationRunDetail[];
  activeRun: MigrationRunDetail;
  onSelectRun: (migrationId: string) => void;
  onSelectWave: (waveIndex: number) => void;
  onSetInspectorTab: (tab: InspectorTab) => void;
  onOpenWizard: () => void;
}

export function CommandPalette({
  open,
  onOpenChange,
  runs,
  activeRun,
  onSelectRun,
  onSelectWave,
  onSetInspectorTab,
  onOpenWizard,
}: CommandPaletteProps) {
  const { theme, setTheme } = useTheme();

  React.useEffect(() => {
    const down = (e: KeyboardEvent) => {
      if (e.key === "k" && (e.metaKey || e.ctrlKey)) {
        e.preventDefault();
        onOpenChange(!open);
      }
    };
    document.addEventListener("keydown", down);
    return () => document.removeEventListener("keydown", down);
  }, [open, onOpenChange]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-black/55 pt-[16vh] backdrop-blur-[2px]"
      onClick={() => onOpenChange(false)}
    >
      <div
        className="w-[min(540px,92vw)] overflow-hidden rounded-xl border border-[var(--border-strong)] bg-[var(--bg-surface)] shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <Command label="MigrateForge Command Palette" className="w-full">
          <Command.Input
            placeholder="Jump to wave, inspector tab, scenario, or action..."
            className="w-full border-b border-[var(--border-subtle)] bg-transparent px-4 py-3 text-xs text-[var(--fg-primary)] placeholder:text-[var(--fg-muted)] focus:outline-none"
            autoFocus
          />
          <Command.List className="max-h-72 overflow-y-auto p-2 text-xs">
            <Command.Empty className="py-6 text-center text-[var(--fg-muted)]">
              No matching commands.
            </Command.Empty>

            <Command.Group
              heading="Actions"
              className="mb-2 text-[10px] font-semibold uppercase tracking-wider text-[var(--fg-muted)]"
            >
              <Command.Item
                onSelect={() => {
                  onOpenWizard();
                  onOpenChange(false);
                }}
                className="flex cursor-pointer items-center gap-2 rounded-md px-2.5 py-2 text-xs font-normal normal-case text-[var(--fg-primary)] aria-selected:bg-[var(--bg-elevated)]"
              >
                <Plus className="h-3.5 w-3.5 text-indigo-500" />
                New Migration Configurator Wizard
              </Command.Item>
              <Command.Item
                onSelect={() => {
                  setTheme(theme === "dark" ? "light" : "dark");
                  onOpenChange(false);
                }}
                className="flex cursor-pointer items-center gap-2 rounded-md px-2.5 py-2 text-xs font-normal normal-case text-[var(--fg-primary)] aria-selected:bg-[var(--bg-elevated)]"
              >
                {theme === "dark" ? (
                  <Sun className="h-3.5 w-3.5 text-amber-400" />
                ) : (
                  <Moon className="h-3.5 w-3.5 text-indigo-500" />
                )}
                Toggle Dark / Light Theme
              </Command.Item>
            </Command.Group>

            <Command.Group
              heading="Inspector Tabs"
              className="mb-2 text-[10px] font-semibold uppercase tracking-wider text-[var(--fg-muted)]"
            >
              {(
                [
                  { id: "diff", label: "Code Diff Viewer", icon: FileCode2 },
                  {
                    id: "screenshots",
                    label: "Legacy vs. Migrated Screenshots",
                    icon: Eye,
                  },
                  {
                    id: "hits",
                    label: "Deprecation & DOM Hits Table",
                    icon: Table2,
                  },
                  {
                    id: "metrics",
                    label: "Metrics & Cost Burndown",
                    icon: BarChart3,
                  },
                ] as const
              ).map((tab) => (
                <Command.Item
                  key={tab.id}
                  onSelect={() => {
                    onSetInspectorTab(tab.id);
                    onOpenChange(false);
                  }}
                  className="flex cursor-pointer items-center gap-2 rounded-md px-2.5 py-2 text-xs font-normal normal-case text-[var(--fg-primary)] aria-selected:bg-[var(--bg-elevated)]"
                >
                  <tab.icon className="h-3.5 w-3.5 text-[var(--fg-muted)]" />
                  {tab.label}
                </Command.Item>
              ))}
            </Command.Group>

            <Command.Group
              heading="Waves in Active Run"
              className="mb-2 text-[10px] font-semibold uppercase tracking-wider text-[var(--fg-muted)]"
            >
              {activeRun.waves.map((w) => (
                <Command.Item
                  key={w.wave_index}
                  onSelect={() => {
                    onSelectWave(w.wave_index);
                    onOpenChange(false);
                  }}
                  className="flex cursor-pointer items-center justify-between gap-2 rounded-md px-2.5 py-2 text-xs font-normal normal-case text-[var(--fg-primary)] aria-selected:bg-[var(--bg-elevated)]"
                >
                  <span>
                    Wave {w.wave_index}: {w.title}
                  </span>
                  <span className="font-mono text-[10px] text-[var(--fg-muted)]">
                    {w.status}
                  </span>
                </Command.Item>
              ))}
            </Command.Group>

            <Command.Group
              heading="Switch Active Run"
              className="text-[10px] font-semibold uppercase tracking-wider text-[var(--fg-muted)]"
            >
              {runs.map((r) => (
                <Command.Item
                  key={r.migration_id}
                  onSelect={() => {
                    onSelectRun(r.migration_id);
                    onOpenChange(false);
                  }}
                  className="flex cursor-pointer items-center gap-2 rounded-md px-2.5 py-2 text-xs font-normal normal-case text-[var(--fg-primary)] aria-selected:bg-[var(--bg-elevated)]"
                >
                  <GitBranch className="h-3.5 w-3.5 text-[var(--fg-muted)]" />
                  {r.title}
                </Command.Item>
              ))}
            </Command.Group>
          </Command.List>
        </Command>
      </div>
    </div>
  );
}
