"use client";

import * as React from "react";
import {
  CheckCircle2,
  Columns2,
  Eye,
  Monitor,
  SlidersHorizontal,
  Smartphone,
  Terminal,
} from "lucide-react";
import { Badge, Button } from "@/components/ui/primitives";
import { resolveArtifactUrl } from "@/lib/api-client";
import type { DependencyWave } from "@/lib/api-types";
import { cn } from "@/lib/utils";

export interface ScreenshotComparatorProps {
  migrationId: string;
  wave: DependencyWave;
}

export function ScreenshotComparator({
  migrationId,
  wave,
}: ScreenshotComparatorProps) {
  const pairs = wave.verification?.screenshot_pairs ?? [];
  const [viewport, setViewport] = React.useState<"desktop" | "mobile">(
    "desktop",
  );
  const [compareMode, setCompareMode] = React.useState<"side_by_side" | "slider">(
    "side_by_side",
  );
  const [sliderPos, setSliderPos] = React.useState<number>(50);

  const routes = React.useMemo(
    () => Array.from(new Set(pairs.map((p) => p.route))),
    [pairs],
  );
  const [selectedRoute, setSelectedRoute] = React.useState<string>(
    routes[0] ?? "/",
  );

  React.useEffect(() => {
    if (routes.length > 0 && !routes.includes(selectedRoute)) {
      setSelectedRoute(routes[0]);
    }
  }, [routes, selectedRoute]);

  const activePair =
    pairs.find((p) => p.route === selectedRoute && p.viewport === viewport) ??
    pairs.find((p) => p.viewport === viewport) ??
    pairs[0] ??
    null;

  if (!activePair) {
    return (
      <div
        data-testid="screenshot-comparator-empty"
        className="flex h-full flex-col items-center justify-center gap-2 p-6 text-center text-xs text-[var(--fg-muted)]"
      >
        <Eye className="h-7 w-7 opacity-40" />
        <p className="font-medium text-[var(--fg-secondary)]">
          No Legacy-vs-Migrated screenshots for Wave {wave.wave_index}
        </p>
        <p className="max-w-md">
          Advisory visual comparisons are captured in the offline{" "}
          <code className="font-mono">node22-pw</code> Playwright sandbox during
          Track B Frontend Modernization waves.
        </p>
      </div>
    );
  }

  const diffPercent = (activePair.visual_diff_score * 100).toFixed(1);
  const advisoryVariant =
    activePair.advisory_status === "pass"
      ? "emerald"
      : activePair.advisory_status === "review"
        ? "amber"
        : "rose";

  const legacySrc = resolveArtifactUrl(migrationId, activePair.legacy_url);
  const migratedSrc = resolveArtifactUrl(migrationId, activePair.migrated_url);

  return (
    <div
      data-testid="screenshot-comparator"
      className="flex h-full flex-col overflow-hidden"
    >
      {/* Controls Strip */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] bg-[var(--bg-elevated)]/60 px-3 py-1.5">
        <div className="flex flex-wrap items-center gap-2">
          {/* Desktop / Mobile Viewport Toggle */}
          <div className="inline-flex rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-0.5">
            <Button
              type="button"
              size="xs"
              variant={viewport === "desktop" ? "default" : "ghost"}
              onClick={() => setViewport("desktop")}
              data-testid="viewport-desktop-btn"
              className="h-6 px-2"
            >
              <Monitor className="h-3 w-3" />
              Desktop
            </Button>
            <Button
              type="button"
              size="xs"
              variant={viewport === "mobile" ? "default" : "ghost"}
              onClick={() => setViewport("mobile")}
              data-testid="viewport-mobile-btn"
              className="h-6 px-2"
            >
              <Smartphone className="h-3 w-3" />
              Mobile
            </Button>
          </div>

          {/* Side-by-Side / Slider Toggle */}
          <div className="inline-flex rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-0.5">
            <Button
              type="button"
              size="xs"
              variant={compareMode === "side_by_side" ? "default" : "ghost"}
              onClick={() => setCompareMode("side_by_side")}
              className="h-6 px-2"
            >
              <Columns2 className="h-3 w-3" />
              Side-by-Side
            </Button>
            <Button
              type="button"
              size="xs"
              variant={compareMode === "slider" ? "default" : "ghost"}
              onClick={() => setCompareMode("slider")}
              className="h-6 px-2"
            >
              <SlidersHorizontal className="h-3 w-3" />
              Overlay
            </Button>
          </div>

          {routes.length > 0 && (
            <div className="flex items-center gap-1">
              {routes.map((route) => (
                <button
                  key={route}
                  type="button"
                  onClick={() => setSelectedRoute(route)}
                  className={cn(
                    "rounded border px-2 py-0.5 font-mono text-[11px] cursor-pointer",
                    selectedRoute === route
                      ? "border-indigo-500/60 bg-indigo-500/10 text-[var(--fg-primary)]"
                      : "border-[var(--border-subtle)] text-[var(--fg-muted)]",
                  )}
                >
                  {route}
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Gate 2 + Advisory Gate 3 Badges */}
        <div className="flex flex-wrap items-center gap-1.5">
          <Badge
            variant={activePair.playwright_passed ? "emerald" : "rose"}
            data-testid="playwright-parity-badge"
          >
            <CheckCircle2 className="h-3 w-3" />
            Playwright E2E {activePair.playwright_passed ? "PASS" : "FAIL"}
          </Badge>
          <Badge
            variant={activePair.console_errors === 0 ? "emerald" : "rose"}
          >
            <Terminal className="h-3 w-3" />
            {activePair.console_errors} console errors
          </Badge>
          <Badge
            variant={advisoryVariant}
            data-testid="visual-diff-score-badge"
          >
            Advisory Visual Diff: {diffPercent}% ({activePair.advisory_status})
          </Badge>
        </div>
      </div>

      {/* Viewport Comparison Canvas */}
      <div className="flex-1 overflow-auto p-3">
        {compareMode === "side_by_side" ? (
          <div className="grid gap-3 md:grid-cols-2">
            <figure className="flex flex-col overflow-hidden rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)]">
              <figcaption className="flex items-center justify-between border-b border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 text-[11px]">
                <span className="font-semibold text-[var(--fg-primary)]">
                  Legacy Baseline ({viewport})
                </span>
                <span className="font-mono text-[10px] text-[var(--fg-muted)]">
                  {activePair.route}
                </span>
              </figcaption>
              <div className="flex items-center justify-center p-3">
                <img
                  src={legacySrc}
                  alt={`Legacy ${viewport} screenshot for ${activePair.route}`}
                  data-testid="legacy-screenshot-img"
                  className={cn(
                    "rounded border border-[var(--border-subtle)] object-contain shadow-xs",
                    viewport === "mobile" ? "max-h-[340px]" : "w-full",
                  )}
                />
              </div>
            </figure>

            <figure className="flex flex-col overflow-hidden rounded-lg border border-indigo-500/40 bg-[var(--bg-canvas)]">
              <figcaption className="flex items-center justify-between border-b border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 text-[11px]">
                <span className="font-semibold text-indigo-600 dark:text-indigo-300">
                  Migrated Build ({viewport})
                </span>
                <span className="font-mono text-[10px] text-[var(--fg-muted)]">
                  {activePair.route}
                </span>
              </figcaption>
              <div className="flex items-center justify-center p-3">
                <img
                  src={migratedSrc}
                  alt={`Migrated ${viewport} screenshot for ${activePair.route}`}
                  data-testid="migrated-screenshot-img"
                  className={cn(
                    "rounded border border-[var(--border-subtle)] object-contain shadow-xs",
                    viewport === "mobile" ? "max-h-[340px]" : "w-full",
                  )}
                />
              </div>
            </figure>
          </div>
        ) : (
          <div className="mx-auto max-w-2xl space-y-2">
            <div className="flex items-center justify-between text-[11px] text-[var(--fg-muted)]">
              <span>Legacy ({sliderPos}%)</span>
              <input
                type="range"
                aria-label="Visual comparison split"
                min={0}
                max={100}
                value={sliderPos}
                onChange={(e) => setSliderPos(Number(e.target.value))}
                className="mx-3 flex-1 accent-indigo-600"
              />
              <span>Migrated ({100 - sliderPos}%)</span>
            </div>
            <div className="relative overflow-hidden rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)]">
              <img
                src={migratedSrc}
                alt="Migrated overlay"
                className="block w-full object-contain"
              />
              <div
                className="absolute inset-0 overflow-hidden"
                style={{ width: `${sliderPos}%` }}
              >
                <img
                  src={legacySrc}
                  alt="Legacy overlay"
                  className="block h-full w-full max-w-none object-cover object-left"
                />
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
