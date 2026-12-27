"use client";

import * as React from "react";
import {
  Background,
  Controls,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from "@xyflow/react";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Flag,
  GitMerge,
  Layers,
  Loader2,
  Package,
  PauseCircle,
  Split,
  XCircle,
} from "lucide-react";
import { Badge } from "@/components/ui/primitives";
import type {
  DependencyWave,
  SharedHtmlFragment,
  WaveStatus,
} from "@/lib/api-types";
import { cn, formatUsd } from "@/lib/utils";

export interface WaveStatusMeta {
  label: string;
  borderClass: string;
  dotClass: string;
  badgeVariant: "neutral" | "amber" | "emerald" | "indigo" | "rose";
  ringClass: string;
}

export function getWaveStatusStyles(status: WaveStatus): WaveStatusMeta {
  switch (status) {
    case "verified":
      return {
        label: "Verified",
        borderClass: "border-emerald-500/60",
        dotClass: "bg-emerald-500",
        badgeVariant: "emerald",
        ringClass: "ring-emerald-500/30",
      };
    case "awaiting_hitl":
      return {
        label: "Awaiting HITL",
        borderClass: "border-indigo-500",
        dotClass: "bg-indigo-500",
        badgeVariant: "indigo",
        ringClass: "ring-indigo-500/40",
      };
    case "migrating":
      return {
        label: "Migrating",
        borderClass: "border-amber-500/70",
        dotClass: "bg-amber-500 animate-pulse",
        badgeVariant: "amber",
        ringClass: "ring-amber-500/30",
      };
    case "degraded":
    case "rejected":
      return {
        label: status === "rejected" ? "Rejected" : "Degraded",
        borderClass: "border-rose-500/70",
        dotClass: "bg-rose-500",
        badgeVariant: "rose",
        ringClass: "ring-rose-500/30",
      };
    case "pending":
    default:
      return {
        label: "Pending",
        borderClass: "border-zinc-400/50 dark:border-zinc-700",
        dotClass: "bg-zinc-400",
        badgeVariant: "neutral",
        ringClass: "ring-zinc-400/20",
      };
  }
}

export interface WaveNodeData extends Record<string, unknown> {
  wave: DependencyWave;
  selected: boolean;
  onSelect: (waveIndex: number) => void;
}

export function WaveNodeCard({
  wave,
  selected,
  onSelect,
}: {
  wave: DependencyWave;
  selected: boolean;
  onSelect: (waveIndex: number) => void;
}) {
  const styles = getWaveStatusStyles(wave.status);
  const sccCount = wave.scc_groups.length;

  const StatusIcon =
    wave.status === "verified"
      ? CheckCircle2
      : wave.status === "awaiting_hitl"
        ? PauseCircle
        : wave.status === "migrating"
          ? Loader2
          : wave.status === "rejected"
            ? XCircle
            : wave.status === "degraded"
              ? AlertTriangle
              : Clock;

  return (
    <button
      type="button"
      onClick={() => onSelect(wave.wave_index)}
      data-testid={`wave-node-${wave.wave_index}`}
      data-wave-status={wave.status}
      className={cn(
        "group relative flex w-[230px] flex-col gap-2 rounded-lg border-2 bg-[var(--bg-surface)] p-3 text-left shadow-xs transition-all cursor-pointer",
        styles.borderClass,
        selected && `ring-4 ${styles.ringClass}`,
      )}
    >
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5">
          <span className={cn("h-2 w-2 rounded-full", styles.dotClass)} />
          <span className="font-mono text-[11px] font-semibold text-[var(--fg-primary)]">
            Wave {wave.wave_index}
          </span>
          <Badge variant="neutral" className="text-[10px] font-mono">
            {wave.wave_kind}
          </Badge>
        </div>
        <StatusIcon
          className={cn(
            "h-3.5 w-3.5",
            wave.status === "verified" && "text-emerald-500",
            wave.status === "awaiting_hitl" && "text-indigo-500",
            wave.status === "migrating" && "animate-spin text-amber-500",
            (wave.status === "degraded" || wave.status === "rejected") &&
              "text-rose-500",
            wave.status === "pending" && "text-zinc-400",
          )}
        />
      </div>

      <div className="line-clamp-1 text-xs font-semibold text-[var(--fg-primary)]">
        {wave.title}
      </div>

      <div className="flex flex-wrap items-center gap-1">
        <Badge variant={styles.badgeVariant}>{styles.label}</Badge>
        <Badge variant="neutral">{wave.files.length} files</Badge>
        {wave.domain_id && (
          <Badge
            variant="sky"
            data-testid={`wave-domain-badge-${wave.wave_index}`}
            className="font-mono"
          >
            {wave.domain_id}
          </Badge>
        )}
        {wave.is_milestone && (
          <Badge
            variant="indigo"
            data-testid={`wave-milestone-badge-${wave.wave_index}`}
          >
            <Flag className="h-2.5 w-2.5" />
            Milestone
          </Badge>
        )}
        {wave.parallel_group !== null && wave.parallel_group !== undefined && (
          <Badge
            variant="neutral"
            data-testid={`wave-parallel-badge-${wave.wave_index}`}
            className="font-mono"
          >
            <Split className="h-2.5 w-2.5" />
            Parallel #{wave.parallel_group}
          </Badge>
        )}
        {sccCount > 0 && (
          <Badge
            variant="amber"
            data-testid={`wave-scc-badge-${wave.wave_index}`}
            title={`Condensed SCC cycle: ${wave.scc_groups.map((g) => g.join(" ↔ ")).join("; ")}`}
          >
            <GitMerge className="h-2.5 w-2.5" />
            SCC ×{sccCount}
          </Badge>
        )}
      </div>

      <div className="flex items-center justify-between border-t border-[var(--border-subtle)] pt-1.5 text-[10px] text-[var(--fg-muted)] tabular-nums">
        <span>
          {wave.verification
            ? `AST: ${wave.verification.remaining_ast_violations} remaining`
            : `${wave.deprecation_hits.length} AST hits queued`}
        </span>
        <span className="font-mono">
          {wave.verification ? formatUsd(wave.verification.wave_cost_usd) : "—"}
        </span>
      </div>
    </button>
  );
}

function WaveFlowNode({ data }: NodeProps<Node<WaveNodeData>>) {
  return (
    <div>
      <Handle
        type="target"
        position={Position.Left}
        className="!h-2 !w-2 !border-0 !bg-zinc-400 dark:!bg-zinc-600"
      />
      <WaveNodeCard
        wave={data.wave}
        selected={data.selected}
        onSelect={data.onSelect}
      />
      <Handle
        type="source"
        position={Position.Right}
        className="!h-2 !w-2 !border-0 !bg-zinc-400 dark:!bg-zinc-600"
      />
    </div>
  );
}

const NODE_TYPES = {
  waveNode: WaveFlowNode,
};

export interface WaveDagCanvasProps {
  waves: DependencyWave[];
  selectedWaveIndex: number;
  onSelectWave: (waveIndex: number) => void;
  detectedVendorLibs?: string[];
  sharedFragments?: SharedHtmlFragment[];
}

export function WaveDagCanvas({
  waves,
  selectedWaveIndex,
  onSelectWave,
  detectedVendorLibs = [],
  sharedFragments = [],
}: WaveDagCanvasProps) {
  const { nodes, edges } = React.useMemo(() => {
    const computedNodes: Node<WaveNodeData>[] = waves.map((wave, idx) => ({
      id: `wave-${wave.wave_index}`,
      type: "waveNode",
      position: {
        x: 32 + idx * 285,
        y: idx % 2 === 0 ? 48 : 88,
      },
      data: {
        wave,
        selected: wave.wave_index === selectedWaveIndex,
        onSelect: onSelectWave,
      },
    }));

    const computedEdges: Edge[] = [];
    for (const wave of waves) {
      for (const dep of wave.depends_on_waves) {
        const isActiveEdge =
          wave.status === "migrating" || wave.status === "awaiting_hitl";
        computedEdges.push({
          id: `e-${dep}-${wave.wave_index}`,
          source: `wave-${dep}`,
          target: `wave-${wave.wave_index}`,
          animated: isActiveEdge,
          markerEnd: {
            type: MarkerType.ArrowClosed,
            width: 14,
            height: 14,
            color: isActiveEdge ? "#6366f1" : "#71717a",
          },
          style: {
            stroke: isActiveEdge ? "#6366f1" : "#71717a",
            strokeWidth: isActiveEdge ? 2 : 1.5,
          },
        });
      }
    }
    return { nodes: computedNodes, edges: computedEdges };
  }, [waves, selectedWaveIndex, onSelectWave]);

  return (
    <div
      data-testid="wave-dag-canvas"
      className="relative flex h-full w-full flex-col bg-[var(--bg-canvas)]"
    >
      {/* Legend header */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-semibold text-[var(--fg-primary)]">
            Topological Wave DAG
          </span>
          <Badge variant="neutral">{waves.length} waves</Badge>
          {(detectedVendorLibs.length > 0 || sharedFragments.length > 0) && (
            <Badge
              variant="sky"
              data-testid="dag-scale-summary-chip"
              title={`Excluded vendor libs: ${detectedVendorLibs.join(", ") || "none"} | Shared HTML fragments: ${sharedFragments.map((f) => `<${f.tag}> ×${f.occurrence_count}`).join(", ") || "none"}`}
            >
              <Package className="h-3 w-3" />
              {detectedVendorLibs.length} vendor libs skipped
              <span className="opacity-50">·</span>
              <Layers className="h-3 w-3" />
              {sharedFragments.length} shared HTML fragments
            </Badge>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-3 text-[10px] text-[var(--fg-muted)]">
          <span className="inline-flex items-center gap-1">
            <span className="h-2 w-2 rounded-full bg-zinc-400" />
            Pending
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2 w-2 rounded-full bg-amber-500" />
            Migrating
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2 w-2 rounded-full bg-emerald-500" />
            Verified
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2 w-2 rounded-full bg-indigo-500" />
            Awaiting HITL
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2 w-2 rounded-full bg-rose-500" />
            Degraded / Rejected
          </span>
        </div>
      </div>

      {/* React Flow canvas */}
      <div className="relative flex-1">
        <ReactFlow
          nodes={nodes}
          edges={edges}
          nodeTypes={NODE_TYPES}
          fitView
          fitViewOptions={{ padding: 0.2 }}
          minZoom={0.45}
          maxZoom={1.4}
          nodesDraggable={false}
          nodesConnectable={false}
          proOptions={{ hideAttribution: true }}
        >
          <Background gap={18} size={1} color="var(--border-subtle)" />
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>
    </div>
  );
}
