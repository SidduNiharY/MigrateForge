"use client";

import * as React from "react";
import {
  Cpu,
  DollarSign,
  Lock,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { Badge, Input, SelectNative } from "@/components/ui/primitives";
import type {
  ClearanceLevel,
  ProviderAvailability,
  ProviderId,
  ProviderRoutingConfig,
} from "@/lib/api-types";
import { resolveEffectiveRouting } from "@/store/war-room-store";
import { cn, formatUsd } from "@/lib/utils";

export interface ProviderPrivacyBarProps {
  providers: ProviderAvailability[];
  routing: ProviderRoutingConfig;
  clearance: ClearanceLevel;
  tenantId: string;
  currentSpendUsd: number;
  onUpdateRouting: (patch: Partial<ProviderRoutingConfig>) => void;
  onChangeClearance: (clearance: ClearanceLevel) => void;
  compact?: boolean;
}

export function ProviderPrivacyBar({
  providers,
  routing,
  clearance,
  tenantId,
  currentSpendUsd,
  onUpdateRouting,
  onChangeClearance,
  compact = false,
}: ProviderPrivacyBarProps) {
  const resolution = resolveEffectiveRouting(routing, clearance);
  const isHybrid =
    resolution.effective.fast_provider !== resolution.effective.coding_provider;

  const fastProviderObj = providers.find(
    (p) => p.provider === routing.fast_provider,
  );
  const codingProviderObj = providers.find(
    (p) => p.provider === routing.coding_provider,
  );

  const handleFastProviderChange = (providerId: ProviderId) => {
    const found = providers.find((p) => p.provider === providerId);
    onUpdateRouting({
      fast_provider: providerId,
      fast_model: found?.default_fast_model ?? routing.fast_model,
    });
  };

  const handleCodingProviderChange = (providerId: ProviderId) => {
    const found = providers.find((p) => p.provider === providerId);
    onUpdateRouting({
      coding_provider: providerId,
      coding_model: found?.default_coding_model ?? routing.coding_model,
    });
  };

  const budgetPercent =
    routing.max_run_budget_usd && routing.max_run_budget_usd > 0
      ? Math.min(100, (currentSpendUsd / routing.max_run_budget_usd) * 100)
      : 0;

  return (
    <div
      data-testid="provider-privacy-bar"
      className={cn(
        "flex flex-col gap-2 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2",
        compact && "rounded-lg border",
      )}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        {/* Provider availability badges (server-managed only, never accepts raw keys) */}
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="mr-1 inline-flex items-center gap-1 text-[11px] font-medium text-[var(--fg-muted)]">
            <Cpu className="h-3.5 w-3.5" />
            Providers
          </span>
          {providers.map((p) => (
            <Badge
              key={p.provider}
              variant={p.available ? (p.is_local ? "emerald" : "sky") : "neutral"}
              title={p.status_note}
              data-testid={`provider-badge-${p.provider}`}
            >
              <span
                className={cn(
                  "h-1.5 w-1.5 rounded-full",
                  p.available
                    ? p.is_local
                      ? "bg-emerald-500"
                      : "bg-sky-500"
                    : "bg-zinc-400",
                )}
              />
              {p.display_name}
            </Badge>
          ))}
          {isHybrid && (
            <Badge variant="indigo" data-testid="hybrid-mode-badge">
              <Sparkles className="h-3 w-3" />
              Hybrid Routing
            </Badge>
          )}
        </div>

        {/* Fast / Coding Model Selectors + Budget + Clearance */}
        <div className="flex flex-wrap items-center gap-2">
          {/* Fast tier */}
          <div className="flex items-center gap-1">
            <label
              htmlFor="fast-provider-select"
              className="text-[11px] font-medium text-[var(--fg-muted)]"
            >
              Fast
            </label>
            <SelectNative
              id="fast-provider-select"
              aria-label="Fast provider"
              value={routing.fast_provider}
              onChange={(e) =>
                handleFastProviderChange(e.target.value as ProviderId)
              }
              className="h-7 text-[11px]"
            >
              {providers.map((p) => (
                <option
                  key={p.provider}
                  value={p.provider}
                  disabled={!p.available}
                >
                  {p.display_name}
                  {!p.available ? " (Unavailable)" : ""}
                </option>
              ))}
            </SelectNative>
            <SelectNative
              id="fast-model-select"
              aria-label="Fast model"
              value={routing.fast_model}
              onChange={(e) => onUpdateRouting({ fast_model: e.target.value })}
              className="h-7 max-w-[155px] text-[11px] font-mono"
            >
              {(fastProviderObj?.models ?? []).map((m) => (
                <option key={m.id} value={m.id}>
                  {m.id}
                </option>
              ))}
            </SelectNative>
          </div>

          {/* Coding tier */}
          <div className="flex items-center gap-1">
            <label
              htmlFor="coding-provider-select"
              className="text-[11px] font-medium text-[var(--fg-muted)]"
            >
              Coding
            </label>
            <SelectNative
              id="coding-provider-select"
              aria-label="Coding provider"
              value={routing.coding_provider}
              onChange={(e) =>
                handleCodingProviderChange(e.target.value as ProviderId)
              }
              className="h-7 text-[11px]"
            >
              {providers.map((p) => (
                <option
                  key={p.provider}
                  value={p.provider}
                  disabled={!p.available}
                >
                  {p.display_name}
                  {!p.available ? " (Unavailable)" : ""}
                </option>
              ))}
            </SelectNative>
            <SelectNative
              id="coding-model-select"
              aria-label="Coding model"
              value={routing.coding_model}
              onChange={(e) =>
                onUpdateRouting({ coding_model: e.target.value })
              }
              className="h-7 max-w-[205px] text-[11px] font-mono"
            >
              {(codingProviderObj?.models ?? []).map((m) => (
                <option key={m.id} value={m.id}>
                  {m.id}
                </option>
              ))}
            </SelectNative>
          </div>

          {/* Budget cap */}
          <div className="flex items-center gap-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2 py-0.5">
            <DollarSign className="h-3 w-3 text-[var(--fg-muted)]" />
            <span className="text-[11px] tabular-nums text-[var(--fg-secondary)]">
              {formatUsd(currentSpendUsd)} /
            </span>
            <Input
              aria-label="Max run budget USD"
              type="number"
              min={0}
              step={0.25}
              placeholder="No cap"
              value={routing.max_run_budget_usd ?? ""}
              onChange={(e) => {
                const raw = e.target.value.trim();
                onUpdateRouting({
                  max_run_budget_usd: raw === "" ? null : Number(raw),
                });
              }}
              className="h-6 w-16 border-0 bg-transparent px-1 text-[11px] font-mono tabular-nums focus-visible:ring-0"
            />
            {routing.max_run_budget_usd !== null &&
              routing.max_run_budget_usd > 0 && (
                <div
                  className="h-1.5 w-10 overflow-hidden rounded-full bg-zinc-300 dark:bg-zinc-700"
                  title={`${budgetPercent.toFixed(0)}% of budget used`}
                >
                  <div
                    className={cn(
                      "h-full transition-all",
                      budgetPercent > 85 ? "bg-rose-500" : "bg-indigo-500",
                    )}
                    style={{ width: `${budgetPercent}%` }}
                  />
                </div>
              )}
          </div>

          {/* Persona / Clearance */}
          <div className="flex items-center gap-1.5">
            <label
              htmlFor="clearance-select"
              className="inline-flex items-center gap-1 text-[11px] font-medium text-[var(--fg-muted)]"
            >
              {clearance === "restricted" ? (
                <Lock className="h-3 w-3 text-amber-500" />
              ) : (
                <ShieldCheck className="h-3 w-3 text-emerald-500" />
              )}
              Clearance
            </label>
            <SelectNative
              id="clearance-select"
              aria-label="Persona clearance level"
              value={clearance}
              onChange={(e) =>
                onChangeClearance(e.target.value as ClearanceLevel)
              }
              className={cn(
                "h-7 text-[11px] font-medium",
                clearance === "restricted" &&
                  "border-amber-500/60 text-amber-700 dark:text-amber-300",
              )}
            >
              <option value="public">public ({tenantId})</option>
              <option value="internal">internal ({tenantId})</option>
              <option value="restricted">restricted ({tenantId})</option>
            </SelectNative>
          </div>
        </div>
      </div>

      {/* Restricted Clearance Local Ollama Auto-Fallback Notice */}
      {clearance === "restricted" && (
        <div
          role="alert"
          data-testid="restricted-clearance-notice"
          className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-amber-500/30 bg-amber-500/10 px-2.5 py-1.5 text-[11px] text-amber-800 dark:text-amber-200"
        >
          <div className="flex items-center gap-2">
            <ShieldAlert className="h-3.5 w-3.5 shrink-0 text-amber-500" />
            <span>
              <strong>Restricted clearance guard active:</strong>{" "}
              {resolution.restrictedFallbackApplied ? (
                <>
                  Cloud provider(s){" "}
                  <code className="rounded bg-amber-500/20 px-1 font-mono">
                    {resolution.blockedProviders.join(", ")}
                  </code>{" "}
                  blocked — automatically falling back to{" "}
                  <strong>
                    Local Ollama ({resolution.effective.fast_model} /{" "}
                    {resolution.effective.coding_model})
                  </strong>{" "}
                  with zero cloud egress.
                </>
              ) : (
                <>
                  Local Ollama enforced ({resolution.effective.fast_model} /{" "}
                  {resolution.effective.coding_model}). Outbound cloud LLM calls
                  are disabled for restricted runs.
                </>
              )}
            </span>
          </div>
          <span className="font-mono text-[10px] opacity-80">
            Presidio PII + RLS Active · Server-Managed Auth Only
          </span>
        </div>
      )}
    </div>
  );
}
