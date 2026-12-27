"use client";

import * as React from "react";
import {
  createColumnHelper,
  flexRender,
  getCoreRowModel,
  getFilteredRowModel,
  getSortedRowModel,
  useReactTable,
  type SortingState,
} from "@tanstack/react-table";
import { ArrowUpDown, Search } from "lucide-react";
import { Badge, Input, SelectNative } from "@/components/ui/primitives";
import type { CodeLanguage, DeprecationHit, MigrationRunDetail } from "@/lib/api-types";

const columnHelper = createColumnHelper<DeprecationHit>();

export interface DeprecationHitsTableProps {
  run: MigrationRunDetail;
  selectedWaveIndex: number;
}

export function DeprecationHitsTable({
  run,
  selectedWaveIndex,
}: DeprecationHitsTableProps) {
  const [scope, setScope] = React.useState<"wave" | "all">("all");
  const [globalFilter, setGlobalFilter] = React.useState("");
  const [langFilter, setLangFilter] = React.useState<CodeLanguage | "all">("all");
  const [sorting, setSorting] = React.useState<SortingState>([]);

  const rawHits = React.useMemo(() => {
    const all = run.waves.flatMap((w) =>
      w.deprecation_hits.map((h) => ({ ...h, wave_index: w.wave_index })),
    );
    const scoped =
      scope === "wave"
        ? all.filter((h) => h.wave_index === selectedWaveIndex)
        : all;
    if (langFilter === "all") return scoped;
    return scoped.filter((h) => h.language === langFilter);
  }, [run.waves, scope, selectedWaveIndex, langFilter]);

  const columns = React.useMemo(
    () => [
      columnHelper.accessor("wave_index", {
        header: "Wave",
        cell: (info) => (
          <span className="font-mono text-[11px] text-[var(--fg-muted)]">
            W{info.getValue() ?? "-"}
          </span>
        ),
      }),
      columnHelper.accessor("file_path", {
        header: "File",
        cell: (info) => (
          <span className="font-mono text-[11px] font-medium text-[var(--fg-primary)]">
            {info.getValue()}:{info.row.original.line_start}
          </span>
        ),
      }),
      columnHelper.accessor("language", {
        header: "Lang",
        cell: (info) => (
          <Badge variant="neutral" className="font-mono uppercase">
            {info.getValue()}
          </Badge>
        ),
      }),
      columnHelper.accessor("rule_id", {
        header: "Rule ID",
        cell: (info) => (
          <Badge variant="indigo" className="font-mono">
            {info.getValue()}
          </Badge>
        ),
      }),
      columnHelper.accessor("matched_snippet", {
        header: "Matched Legacy / DOM Pattern",
        cell: (info) => (
          <code className="block max-w-[240px] truncate rounded bg-rose-500/10 px-1.5 py-0.5 font-mono text-[10px] text-rose-600 dark:text-rose-300">
            {info.getValue()}
          </code>
        ),
      }),
      columnHelper.accessor("replacement_hint", {
        header: "Replacement Hint",
        cell: (info) => (
          <span className="text-[11px] text-[var(--fg-secondary)]">
            {info.getValue()}
          </span>
        ),
      }),
    ],
    [],
  );

  const table = useReactTable({
    data: rawHits,
    columns,
    state: {
      sorting,
      globalFilter,
    },
    onSortingChange: setSorting,
    onGlobalFilterChange: setGlobalFilter,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
  });

  const languages = React.useMemo(() => {
    const set = new Set<CodeLanguage>();
    for (const w of run.waves) {
      for (const h of w.deprecation_hits) {
        set.add(h.language);
      }
    }
    return Array.from(set);
  }, [run.waves]);

  return (
    <div
      data-testid="deprecation-hits-table"
      className="flex h-full flex-col overflow-hidden"
    >
      {/* Filter Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] bg-[var(--bg-elevated)]/60 px-3 py-1.5">
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="pointer-events-none absolute top-1/2 left-2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--fg-muted)]" />
            <Input
              aria-label="Filter deprecation hits"
              placeholder="Search file, rule_id, snippet..."
              value={globalFilter}
              onChange={(e) => setGlobalFilter(e.target.value)}
              className="h-7 w-56 pl-7 text-[11px]"
            />
          </div>

          <SelectNative
            aria-label="Filter by language"
            value={langFilter}
            onChange={(e) =>
              setLangFilter(e.target.value as CodeLanguage | "all")
            }
            className="h-7 text-[11px]"
          >
            <option value="all">All languages</option>
            {languages.map((lang) => (
              <option key={lang} value={lang}>
                {lang}
              </option>
            ))}
          </SelectNative>
        </div>

        <div className="inline-flex rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-0.5 text-[11px]">
          <button
            type="button"
            onClick={() => setScope("wave")}
            className={`rounded px-2 py-0.5 cursor-pointer ${
              scope === "wave"
                ? "bg-zinc-900 text-zinc-50 dark:bg-zinc-100 dark:text-zinc-950"
                : "text-[var(--fg-muted)]"
            }`}
          >
            Wave {selectedWaveIndex}
          </button>
          <button
            type="button"
            onClick={() => setScope("all")}
            className={`rounded px-2 py-0.5 cursor-pointer ${
              scope === "all"
                ? "bg-zinc-900 text-zinc-50 dark:bg-zinc-100 dark:text-zinc-950"
                : "text-[var(--fg-muted)]"
            }`}
          >
            All Waves ({rawHits.length})
          </button>
        </div>
      </div>

      {/* Table */}
      <div className="flex-1 overflow-auto">
        <table className="w-full border-collapse text-left text-xs">
          <thead className="sticky top-0 z-10 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[10px] uppercase tracking-wider text-[var(--fg-muted)]">
            {table.getHeaderGroups().map((hg) => (
              <tr key={hg.id}>
                {hg.headers.map((header) => (
                  <th key={header.id} className="px-3 py-2 font-semibold">
                    <button
                      type="button"
                      onClick={header.column.getToggleSortingHandler()}
                      className="inline-flex items-center gap-1 hover:text-[var(--fg-primary)] cursor-pointer"
                    >
                      {flexRender(
                        header.column.columnDef.header,
                        header.getContext(),
                      )}
                      <ArrowUpDown className="h-3 w-3 opacity-50" />
                    </button>
                  </th>
                ))}
              </tr>
            ))}
          </thead>
          <tbody className="divide-y divide-[var(--border-subtle)]/60">
            {table.getRowModel().rows.length === 0 ? (
              <tr>
                <td
                  colSpan={columns.length}
                  className="px-3 py-8 text-center text-xs text-[var(--fg-muted)]"
                >
                  Zero matching AST deprecation or DOM-binding hits.
                </td>
              </tr>
            ) : (
              table.getRowModel().rows.map((row) => (
                <tr
                  key={row.id}
                  className="hover:bg-[var(--bg-elevated)]/60 transition-colors"
                >
                  {row.getVisibleCells().map((cell) => (
                    <td key={cell.id} className="px-3 py-2 align-middle">
                      {flexRender(
                        cell.column.columnDef.cell,
                        cell.getContext(),
                      )}
                    </td>
                  ))}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
