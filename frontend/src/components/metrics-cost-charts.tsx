"use client";

import * as React from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { MigrationRunDetail } from "@/lib/api-types";
import { formatUsd } from "@/lib/utils";

export interface MetricsCostChartsProps {
  run: MigrationRunDetail;
}

export function MetricsCostCharts({ run }: MetricsCostChartsProps) {
  const verifiedWaves = run.waves.filter((w) => w.status === "verified").length;
  const totalWaves = run.waves.length;
  const eliminatedHits = Math.max(
    0,
    run.total_ast_hits_initial - run.total_ast_hits_remaining,
  );

  const chartData = React.useMemo(() => {
    let runningRemaining = run.total_ast_hits_initial;
    return run.waves.map((wave) => {
      const waveHits = wave.deprecation_hits.length;
      if (wave.status === "verified" || wave.status === "awaiting_hitl") {
        runningRemaining = Math.max(0, runningRemaining - waveHits);
      }
      return {
        name: `W${wave.wave_index}`,
        astRemaining: runningRemaining,
        hitsFixed:
          wave.status === "verified" || wave.status === "awaiting_hitl"
            ? waveHits
            : 0,
        costUsd: Number((wave.verification?.wave_cost_usd ?? 0).toFixed(4)),
      };
    });
  }, [run.waves, run.total_ast_hits_initial]);

  return (
    <div
      data-testid="metrics-cost-charts"
      className="flex h-full flex-col gap-3 overflow-auto p-3"
    >
      {/* KPI Cards */}
      <div className="grid grid-cols-2 gap-2.5 lg:grid-cols-4">
        <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-2.5">
          <div className="text-[10px] font-medium uppercase tracking-wider text-[var(--fg-muted)]">
            Wave Completion
          </div>
          <div className="mt-1 text-lg font-semibold tabular-nums text-[var(--fg-primary)]">
            {verifiedWaves} / {totalWaves}
          </div>
          <div className="text-[10px] text-[var(--fg-muted)]">
            {Math.round((verifiedWaves / Math.max(1, totalWaves)) * 100)}%
            committed to FalkorDB
          </div>
        </div>

        <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-2.5">
          <div className="text-[10px] font-medium uppercase tracking-wider text-[var(--fg-muted)]">
            AST Hits Eliminated
          </div>
          <div className="mt-1 text-lg font-semibold tabular-nums text-emerald-600 dark:text-emerald-400">
            {eliminatedHits} / {run.total_ast_hits_initial}
          </div>
          <div className="text-[10px] text-[var(--fg-muted)]">
            {run.total_ast_hits_remaining} remaining across queued waves
          </div>
        </div>

        <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-2.5">
          <div className="text-[10px] font-medium uppercase tracking-wider text-[var(--fg-muted)]">
            Total Run Spend
          </div>
          <div className="mt-1 font-mono text-lg font-semibold tabular-nums text-[var(--fg-primary)]">
            {formatUsd(run.total_cost_usd)}
          </div>
          <div className="text-[10px] text-[var(--fg-muted)]">
            Cap:{" "}
            {run.spec.routing.max_run_budget_usd !== null
              ? formatUsd(run.spec.routing.max_run_budget_usd)
              : "Unlimited"}
          </div>
        </div>

        <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-2.5">
          <div className="text-[10px] font-medium uppercase tracking-wider text-[var(--fg-muted)]">
            Active Coding Model
          </div>
          <div className="mt-1 truncate font-mono text-xs font-semibold text-indigo-600 dark:text-indigo-300">
            {run.effective_routing.coding_provider}/
            {run.effective_routing.coding_model}
          </div>
          <div className="mt-0.5 text-[10px] text-[var(--fg-muted)]">
            {run.restricted_fallback_applied
              ? "Restricted Ollama fallback"
              : "Prompt caching active"}
          </div>
        </div>
      </div>

      {/* Charts Grid */}
      <div className="grid flex-1 gap-3 lg:grid-cols-2">
        <div className="flex min-h-[190px] flex-col rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3">
          <div className="mb-2 flex items-center justify-between">
            <span className="text-xs font-semibold text-[var(--fg-primary)]">
              AST Deprecation Burndown
            </span>
            <span className="text-[10px] text-[var(--fg-muted)]">
              Remaining hits per wave
            </span>
          </div>
          <div className="h-[160px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={chartData}>
                <CartesianGrid
                  strokeDasharray="3 3"
                  stroke="var(--border-subtle)"
                />
                <XAxis
                  dataKey="name"
                  tick={{ fontSize: 10, fill: "var(--fg-muted)" }}
                />
                <YAxis tick={{ fontSize: 10, fill: "var(--fg-muted)" }} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "var(--bg-surface)",
                    borderColor: "var(--border-strong)",
                    fontSize: "11px",
                  }}
                />
                <Area
                  type="monotone"
                  dataKey="astRemaining"
                  name="Remaining AST Hits"
                  stroke="#6366f1"
                  fill="#6366f1"
                  fillOpacity={0.18}
                  strokeWidth={2}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="flex min-h-[190px] flex-col rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3">
          <div className="mb-2 flex items-center justify-between">
            <span className="text-xs font-semibold text-[var(--fg-primary)]">
              USD Cost per Wave
            </span>
            <span className="text-[10px] text-[var(--fg-muted)]">
              Langfuse + Postgres Cost Ledger
            </span>
          </div>
          <div className="h-[160px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <CartesianGrid
                  strokeDasharray="3 3"
                  stroke="var(--border-subtle)"
                />
                <XAxis
                  dataKey="name"
                  tick={{ fontSize: 10, fill: "var(--fg-muted)" }}
                />
                <YAxis
                  tick={{ fontSize: 10, fill: "var(--fg-muted)" }}
                  tickFormatter={(v: number) => `$${v}`}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "var(--bg-surface)",
                    borderColor: "var(--border-strong)",
                    fontSize: "11px",
                  }}
                />
                <Bar
                  dataKey="costUsd"
                  name="Wave Cost (USD)"
                  fill="#10b981"
                  radius={[4, 4, 0, 0]}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
}
