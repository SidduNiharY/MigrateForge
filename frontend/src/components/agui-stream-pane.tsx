"use client";

import * as React from "react";
import {
  Activity,
  BookOpen,
  ChevronDown,
  ChevronRight,
  Coins,
  PauseCircle,
  Radio,
  ShieldAlert,
  Terminal,
  Wrench,
} from "lucide-react";
import { Badge } from "@/components/ui/primitives";
import type { AguiEvent, BreakingChangeCitation } from "@/lib/agui-events";
import type { MigrationRunDetail } from "@/lib/api-types";
import type { StreamConnectionMode } from "@/store/war-room-store";
import { cn, formatTimestamp, formatUsd } from "@/lib/utils";

type TimelineFilter = "all" | "tools" | "citations" | "gates" | "cost";

function CitationCard({ citation }: { citation: BreakingChangeCitation }) {
  const [open, setOpen] = React.useState(false);

  return (
    <div className="mt-1.5 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-[11px]">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="flex w-full items-center justify-between gap-2 px-2 py-1.5 text-left hover:bg-[var(--bg-elevated)] cursor-pointer"
      >
        <span className="flex items-center gap-1.5 font-medium text-[var(--fg-primary)]">
          {open ? (
            <ChevronDown className="h-3 w-3 text-[var(--fg-muted)]" />
          ) : (
            <ChevronRight className="h-3 w-3 text-[var(--fg-muted)]" />
          )}
          <BookOpen className="h-3 w-3 text-indigo-500" />
          <span className="truncate">{citation.source_title}</span>
        </span>
        <Badge variant="indigo">
          {(citation.relevance_score * 100).toFixed(0)}%
        </Badge>
      </button>

      {open && (
        <div className="space-y-1.5 border-t border-[var(--border-subtle)] px-2.5 py-2">
          {citation.section && (
            <div className="text-[10px] font-medium text-[var(--fg-muted)]">
              Section: {citation.section}
            </div>
          )}
          {citation.old_api && citation.new_api && (
            <div className="space-y-1 rounded bg-[var(--bg-surface)] p-1.5 font-mono text-[10px]">
              <div className="text-rose-500">- {citation.old_api}</div>
              <div className="text-emerald-500">+ {citation.new_api}</div>
            </div>
          )}
          <p className="text-[11px] leading-relaxed text-[var(--fg-secondary)]">
            {citation.excerpt}
          </p>
        </div>
      )}
    </div>
  );
}

export interface AguiStreamPaneProps {
  runs: MigrationRunDetail[];
  activeRun: MigrationRunDetail;
  events: AguiEvent[];
  streamMode: StreamConnectionMode;
  onSelectRun: (migrationId: string) => void;
  onSelectWave: (waveIndex: number) => void;
}

export function AguiStreamPane({
  runs,
  activeRun,
  events,
  streamMode,
  onSelectRun,
  onSelectWave,
}: AguiStreamPaneProps) {
  const [filter, setFilter] = React.useState<TimelineFilter>("all");

  const filteredEvents = React.useMemo(() => {
    return events.filter((evt) => {
      if (filter === "all") return true;
      if (filter === "tools") {
        return evt.type === "TOOL_CALL_START" || evt.type === "TOOL_CALL_RESULT";
      }
      if (filter === "citations") {
        return (
          (evt.type === "STEP_FINISHED" &&
            Boolean(evt.citations && evt.citations.length > 0)) ||
          (evt.type === "TOOL_CALL_RESULT" &&
            Boolean(evt.citations && evt.citations.length > 0))
        );
      }
      if (filter === "gates") {
        return (
          evt.type === "HITL_INTERRUPT" ||
          evt.type === "STATE_DELTA" ||
          evt.type === "RUN_FINISHED" ||
          evt.type === "RUN_ERROR"
        );
      }
      if (filter === "cost") {
        return evt.type === "COST_UPDATE";
      }
      return true;
    });
  }, [events, filter]);

  return (
    <div
      data-testid="agui-stream-pane"
      className="flex h-full flex-col border-r border-[var(--border-subtle)] bg-[var(--bg-surface)]"
    >
      {/* Header */}
      <div className="flex items-center justify-between border-b border-[var(--border-subtle)] px-3 py-2">
        <div className="flex items-center gap-1.5">
          <Terminal className="h-3.5 w-3.5 text-indigo-500" />
          <span className="text-xs font-semibold text-[var(--fg-primary)]">
            AG-UI Stream & Timeline
          </span>
        </div>
        <Badge variant={streamMode === "live" ? "emerald" : "neutral"}>
          <Radio
            className={cn(
              "h-2.5 w-2.5",
              streamMode === "live" && "animate-pulse text-emerald-500",
            )}
          />
          {streamMode === "live" ? "LIVE SSE" : "DEMO STREAM"}
        </Badge>
      </div>

      {/* Run Switcher */}
      <div className="border-b border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-2">
        <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-[var(--fg-muted)]">
          Active Runs
        </div>
        <div className="flex flex-col gap-1">
          {runs.map((run) => {
            const active = run.migration_id === activeRun.migration_id;
            return (
              <button
                key={run.migration_id}
                type="button"
                data-testid={`run-switch-${run.migration_id}`}
                onClick={() => onSelectRun(run.migration_id)}
                className={cn(
                  "flex items-center justify-between gap-2 rounded-md border px-2 py-1.5 text-left text-[11px] transition-colors cursor-pointer",
                  active
                    ? "border-indigo-500/60 bg-indigo-500/10 text-[var(--fg-primary)]"
                    : "border-transparent bg-transparent text-[var(--fg-secondary)] hover:bg-[var(--bg-elevated)]",
                )}
              >
                <span className="truncate font-medium">{run.title}</span>
                <Badge
                  variant={
                    run.status === "completed"
                      ? "emerald"
                      : run.status === "awaiting_hitl"
                        ? "indigo"
                        : run.status === "aborted"
                          ? "rose"
                          : "amber"
                  }
                  className="shrink-0 text-[10px]"
                >
                  {run.status === "awaiting_hitl" ? "HITL" : run.status}
                </Badge>
              </button>
            );
          })}
        </div>
      </div>

      {/* Filter pills */}
      <div className="flex items-center gap-1 border-b border-[var(--border-subtle)] px-2.5 py-1.5">
        {(
          [
            { id: "all", label: "All" },
            { id: "tools", label: "Tools" },
            { id: "citations", label: "Citations" },
            { id: "gates", label: "Gates" },
            { id: "cost", label: "Cost" },
          ] as const
        ).map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => setFilter(tab.id)}
            className={cn(
              "rounded px-2 py-0.5 text-[11px] font-medium transition-colors cursor-pointer",
              filter === tab.id
                ? "bg-zinc-900 text-zinc-50 dark:bg-zinc-100 dark:text-zinc-950"
                : "text-[var(--fg-muted)] hover:bg-[var(--bg-elevated)] hover:text-[var(--fg-primary)]",
            )}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Timeline feed */}
      <div className="flex-1 space-y-2 overflow-y-auto p-3">
        {filteredEvents.length === 0 ? (
          <div className="rounded-lg border border-dashed border-[var(--border-subtle)] p-4 text-center text-xs text-[var(--fg-muted)]">
            No AG-UI events match the current filter.
          </div>
        ) : (
          filteredEvents.map((evt) => (
            <article
              key={evt.id}
              data-testid={`agui-event-${evt.type}`}
              className={cn(
                "rounded-lg border p-2.5 text-xs transition-colors",
                evt.type === "HITL_INTERRUPT"
                  ? "border-indigo-500/50 bg-indigo-500/8"
                  : evt.type === "RUN_ERROR"
                    ? "border-rose-500/50 bg-rose-500/8"
                    : "border-[var(--border-subtle)] bg-[var(--bg-elevated)]/60",
              )}
            >
              <div className="mb-1 flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5">
                  {evt.type === "TOOL_CALL_START" ||
                  evt.type === "TOOL_CALL_RESULT" ? (
                    <Wrench className="h-3 w-3 text-sky-500" />
                  ) : evt.type === "COST_UPDATE" ? (
                    <Coins className="h-3 w-3 text-emerald-500" />
                  ) : evt.type === "HITL_INTERRUPT" ? (
                    <PauseCircle className="h-3 w-3 text-indigo-500" />
                  ) : evt.type === "RUN_ERROR" ? (
                    <ShieldAlert className="h-3 w-3 text-rose-500" />
                  ) : (
                    <Activity className="h-3 w-3 text-zinc-400" />
                  )}
                  <span className="font-mono text-[10px] font-semibold uppercase tracking-wide text-[var(--fg-secondary)]">
                    {evt.type}
                  </span>
                  {evt.wave_index !== undefined && (
                    <button
                      type="button"
                      onClick={() => onSelectWave(evt.wave_index!)}
                      className="rounded bg-[var(--bg-surface)] px-1.5 py-0.5 font-mono text-[10px] text-indigo-500 hover:underline cursor-pointer"
                    >
                      Wave {evt.wave_index}
                    </button>
                  )}
                </div>
                <span className="font-mono text-[10px] text-[var(--fg-muted)] tabular-nums">
                  {formatTimestamp(evt.timestamp)}
                </span>
              </div>

              {evt.type === "RUN_STARTED" && (
                <div className="space-y-1 text-[11px] text-[var(--fg-secondary)]">
                  <div className="font-medium text-[var(--fg-primary)]">
                    {evt.title}
                  </div>
                  <div className="flex flex-wrap gap-1 font-mono text-[10px]">
                    {evt.fast_model && (
                      <Badge variant="neutral">Fast: {evt.fast_model}</Badge>
                    )}
                    {evt.coding_model && (
                      <Badge variant="neutral">Coding: {evt.coding_model}</Badge>
                    )}
                  </div>
                </div>
              )}

              {evt.type === "STEP_STARTED" && (
                <p className="text-[11px] text-[var(--fg-secondary)]">
                  <strong className="font-mono text-[var(--fg-primary)]">
                    {evt.step_name}
                  </strong>
                  : {evt.message}
                </p>
              )}

              {evt.type === "STEP_FINISHED" && (
                <div>
                  <p className="text-[11px] text-[var(--fg-secondary)]">
                    <strong className="font-mono text-[var(--fg-primary)]">
                      {evt.step_name}
                    </strong>
                    : {evt.summary}
                  </p>
                  {evt.citations?.map((c) => (
                    <CitationCard key={c.id} citation={c} />
                  ))}
                </div>
              )}

              {evt.type === "TOOL_CALL_START" && (
                <p className="font-mono text-[11px] text-[var(--fg-secondary)]">
                  {evt.tool_name}({evt.arguments_summary})
                </p>
              )}

              {evt.type === "TOOL_CALL_RESULT" && (
                <div>
                  <p className="text-[11px] text-[var(--fg-secondary)]">
                    <strong className="font-mono text-[var(--fg-primary)]">
                      {evt.tool_name}
                    </strong>
                    : {evt.result_summary}
                  </p>
                  {evt.citations?.map((c) => (
                    <CitationCard key={c.id} citation={c} />
                  ))}
                </div>
              )}

              {evt.type === "STATE_DELTA" && (
                <p className="text-[11px] text-[var(--fg-secondary)]">
                  {evt.summary}
                </p>
              )}

              {evt.type === "COST_UPDATE" && (
                <div className="flex flex-wrap items-center justify-between gap-1 text-[11px] tabular-nums">
                  <span className="font-mono text-[var(--fg-secondary)]">
                    {evt.provider}/{evt.model} ({evt.role})
                  </span>
                  <span className="font-mono font-semibold text-emerald-600 dark:text-emerald-400">
                    +{formatUsd(evt.delta_usd)} · Total{" "}
                    {formatUsd(evt.cumulative_usd)}
                  </span>
                </div>
              )}

              {evt.type === "HITL_INTERRUPT" && (
                <div className="space-y-1 text-[11px]">
                  <div className="font-medium text-indigo-700 dark:text-indigo-300">
                    {evt.wave_title} — Human Review Gate
                  </div>
                  <p className="text-[var(--fg-secondary)]">{evt.message}</p>
                </div>
              )}

              {evt.type === "RUN_FINISHED" && (
                <p className="text-[11px] text-emerald-700 dark:text-emerald-300">
                  {evt.summary}
                </p>
              )}

              {evt.type === "RUN_ERROR" && (
                <p className="text-[11px] text-rose-600 dark:text-rose-300">
                  {evt.message}
                </p>
              )}
            </article>
          ))
        )}
      </div>
    </div>
  );
}
