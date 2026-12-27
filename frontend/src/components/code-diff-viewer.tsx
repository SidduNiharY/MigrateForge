"use client";

import * as React from "react";
import { CheckCircle2, Columns2, FileCode2, Rows3, ShieldCheck } from "lucide-react";
import { Badge, Button } from "@/components/ui/primitives";
import type { DependencyWave } from "@/lib/api-types";
import { cn } from "@/lib/utils";

interface DiffRow {
  oldLine: number | null;
  newLine: number | null;
  oldText: string;
  newText: string;
  kind: "context" | "removed" | "added" | "changed" | "hunk";
}

interface ParsedDiffFile {
  oldPath: string;
  newPath: string;
  rows: DiffRow[];
  additions: number;
  deletions: number;
}

export function parseUnifiedDiff(diffText: string): ParsedDiffFile[] {
  if (!diffText.trim()) return [];
  const lines = diffText.split("\n");
  const files: ParsedDiffFile[] = [];
  let current: ParsedDiffFile | null = null;
  let oldNum = 0;
  let newNum = 0;

  let pendingRemoved: Array<{ line: number; text: string }> = [];
  let pendingAdded: Array<{ line: number; text: string }> = [];

  const flushChanges = () => {
    if (!current) return;
    const count = Math.max(pendingRemoved.length, pendingAdded.length);
    for (let i = 0; i < count; i++) {
      const rem = pendingRemoved[i];
      const add = pendingAdded[i];
      if (rem && add) {
        current.rows.push({
          oldLine: rem.line,
          newLine: add.line,
          oldText: rem.text,
          newText: add.text,
          kind: "changed",
        });
      } else if (rem) {
        current.rows.push({
          oldLine: rem.line,
          newLine: null,
          oldText: rem.text,
          newText: "",
          kind: "removed",
        });
      } else if (add) {
        current.rows.push({
          oldLine: null,
          newLine: add.line,
          oldText: "",
          newText: add.text,
          kind: "added",
        });
      }
    }
    pendingRemoved = [];
    pendingAdded = [];
  };

  for (const raw of lines) {
    if (raw.startsWith("--- ")) {
      flushChanges();
      const oldPath = raw.replace(/^---\s+(a\/)?/, "").trim();
      current = {
        oldPath,
        newPath: oldPath,
        rows: [],
        additions: 0,
        deletions: 0,
      };
      files.push(current);
      continue;
    }
    if (raw.startsWith("+++ ") && current) {
      current.newPath = raw.replace(/^\+\+\+\s+(b\/)?/, "").trim();
      continue;
    }
    if (raw.startsWith("@@ ") && current) {
      flushChanges();
      const match = /@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/.exec(raw);
      if (match) {
        oldNum = Number(match[1]);
        newNum = Number(match[2]);
      }
      current.rows.push({
        oldLine: null,
        newLine: null,
        oldText: raw,
        newText: raw,
        kind: "hunk",
      });
      continue;
    }
    if (!current) continue;

    if (raw.startsWith("-")) {
      pendingRemoved.push({ line: oldNum++, text: raw.slice(1) });
      current.deletions += 1;
    } else if (raw.startsWith("+")) {
      pendingAdded.push({ line: newNum++, text: raw.slice(1) });
      current.additions += 1;
    } else {
      flushChanges();
      const text = raw.startsWith(" ") ? raw.slice(1) : raw;
      current.rows.push({
        oldLine: oldNum++,
        newLine: newNum++,
        oldText: text,
        newText: text,
        kind: "context",
      });
    }
  }
  flushChanges();
  return files;
}

function inferLanguage(path: string): string {
  if (path.endsWith(".py")) return "python";
  if (path.endsWith(".tsx")) return "tsx";
  if (path.endsWith(".ts")) return "typescript";
  if (path.endsWith(".css")) return "css";
  if (path.endsWith(".html")) return "html";
  if (path.endsWith(".json")) return "json";
  return "javascript";
}

export interface CodeDiffViewerProps {
  wave: DependencyWave;
}

export function CodeDiffViewer({ wave }: CodeDiffViewerProps) {
  const [viewMode, setViewMode] = React.useState<"split" | "unified">("split");
  const [highlightedMap, setHighlightedMap] = React.useState<
    Record<string, string>
  >({});

  const diffText = wave.verification?.git_diff ?? "";
  const parsedFiles = React.useMemo(() => parseUnifiedDiff(diffText), [diffText]);
  const [selectedFileIdx, setSelectedFileIdx] = React.useState(0);

  React.useEffect(() => {
    setSelectedFileIdx(0);
  }, [wave.wave_index, diffText]);

  const activeFile = parsedFiles[selectedFileIdx] ?? parsedFiles[0] ?? null;

  // Progressive Shiki syntax enhancement with zero-blocking synchronous fallback
  React.useEffect(() => {
    if (!activeFile) return;
    let cancelled = false;
    const lang = inferLanguage(activeFile.newPath);

    async function runHighlight() {
      try {
        const shiki = await import("shiki");
        const nextMap: Record<string, string> = {};
        const samples = activeFile!.rows.slice(0, 80);
        for (const row of samples) {
          if (row.kind === "hunk") continue;
          if (row.oldText && !nextMap[`o:${row.oldText}`]) {
            const tokens = await shiki.codeToTokens(row.oldText, {
              lang: lang as never,
              theme: "github-dark-default",
            });
            const lineTokens = tokens.tokens[0] ?? [];
            nextMap[`o:${row.oldText}`] = lineTokens
              .map(
                (t) =>
                  `<span style="color:${t.color ?? "inherit"}">${t.content
                    .replace(/&/g, "&amp;")
                    .replace(/</g, "&lt;")
                    .replace(/>/g, "&gt;")}</span>`,
              )
              .join("");
          }
          if (row.newText && !nextMap[`n:${row.newText}`]) {
            const tokens = await shiki.codeToTokens(row.newText, {
              lang: lang as never,
              theme: "github-dark-default",
            });
            const lineTokens = tokens.tokens[0] ?? [];
            nextMap[`n:${row.newText}`] = lineTokens
              .map(
                (t) =>
                  `<span style="color:${t.color ?? "inherit"}">${t.content
                    .replace(/&/g, "&amp;")
                    .replace(/</g, "&lt;")
                    .replace(/>/g, "&gt;")}</span>`,
              )
              .join("");
          }
        }
        if (!cancelled) {
          setHighlightedMap(nextMap);
        }
      } catch {
        // Fallback to plain monospace rendering
      }
    }

    void runHighlight();
    return () => {
      cancelled = true;
    };
  }, [activeFile]);

  if (!activeFile) {
    return (
      <div
        data-testid="code-diff-empty"
        className="flex h-full flex-col items-center justify-center gap-2 p-6 text-center text-xs text-[var(--fg-muted)]"
      >
        <FileCode2 className="h-7 w-7 opacity-40" />
        <p className="font-medium text-[var(--fg-secondary)]">
          No diff generated for Wave {wave.wave_index} yet
        </p>
        <p className="max-w-sm">
          Wave {wave.wave_index} ({wave.title}) is currently{" "}
          <span className="font-mono">{wave.status}</span>. Scoped files:{" "}
          <span className="font-mono">{wave.files.join(", ")}</span>
        </p>
      </div>
    );
  }

  return (
    <div data-testid="code-diff-viewer" className="flex h-full flex-col">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] bg-[var(--bg-elevated)]/60 px-3 py-1.5">
        <div className="flex flex-wrap items-center gap-1.5">
          {parsedFiles.map((file, idx) => (
            <button
              key={`${file.oldPath}-${file.newPath}-${idx}`}
              type="button"
              onClick={() => setSelectedFileIdx(idx)}
              className={cn(
                "inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 font-mono text-[11px] transition-colors cursor-pointer",
                idx === selectedFileIdx
                  ? "border-indigo-500/50 bg-indigo-500/10 text-[var(--fg-primary)]"
                  : "border-[var(--border-subtle)] text-[var(--fg-muted)] hover:text-[var(--fg-primary)]",
              )}
            >
              <FileCode2 className="h-3 w-3" />
              {file.oldPath !== file.newPath
                ? `${file.oldPath} → ${file.newPath}`
                : file.newPath}
              <span className="text-emerald-600 dark:text-emerald-400">
                +{file.additions}
              </span>
              <span className="text-rose-600 dark:text-rose-400">
                -{file.deletions}
              </span>
            </button>
          ))}
        </div>

        <div className="flex items-center gap-2">
          {wave.verification?.no_new_suppressions && (
            <Badge variant="emerald">
              <ShieldCheck className="h-3 w-3" />0 suppressions · 0 raw DOM leaks
            </Badge>
          )}
          {wave.verification?.remaining_ast_violations === 0 && (
            <Badge variant="emerald">
              <CheckCircle2 className="h-3 w-3" />
              ast-grep == 0
            </Badge>
          )}
          <div className="inline-flex rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-0.5">
            <Button
              type="button"
              variant={viewMode === "split" ? "default" : "ghost"}
              size="xs"
              onClick={() => setViewMode("split")}
              className="h-6 px-2"
            >
              <Columns2 className="h-3 w-3" />
              Split
            </Button>
            <Button
              type="button"
              variant={viewMode === "unified" ? "default" : "ghost"}
              size="xs"
              onClick={() => setViewMode("unified")}
              className="h-6 px-2"
            >
              <Rows3 className="h-3 w-3" />
              Unified
            </Button>
          </div>
        </div>
      </div>

      {/* Diff Table */}
      <div className="flex-1 overflow-auto font-mono text-[11px] leading-5">
        {viewMode === "split" ? (
          <table className="w-full border-collapse">
            <thead className="sticky top-0 z-10 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[10px] text-[var(--fg-muted)]">
              <tr>
                <th className="w-10 border-r border-[var(--border-subtle)] px-2 py-1 text-right font-normal">
                  Old
                </th>
                <th className="w-1/2 border-r border-[var(--border-subtle)] px-2 py-1 text-left font-medium">
                  Legacy ({activeFile.oldPath})
                </th>
                <th className="w-10 border-r border-[var(--border-subtle)] px-2 py-1 text-right font-normal">
                  New
                </th>
                <th className="w-1/2 px-2 py-1 text-left font-medium">
                  Migrated ({activeFile.newPath})
                </th>
              </tr>
            </thead>
            <tbody>
              {activeFile.rows.map((row, i) => {
                if (row.kind === "hunk") {
                  return (
                    <tr
                      key={i}
                      className="bg-indigo-500/8 text-[10px] text-indigo-500"
                    >
                      <td colSpan={4} className="px-3 py-0.5">
                        {row.oldText}
                      </td>
                    </tr>
                  );
                }
                const isRemoved =
                  row.kind === "removed" || row.kind === "changed";
                const isAdded = row.kind === "added" || row.kind === "changed";
                const oldHtml = highlightedMap[`o:${row.oldText}`];
                const newHtml = highlightedMap[`n:${row.newText}`];

                return (
                  <tr
                    key={i}
                    className="border-b border-[var(--border-subtle)]/40"
                  >
                    <td
                      className={cn(
                        "w-10 select-none border-r border-[var(--border-subtle)] px-2 text-right text-[10px] text-[var(--fg-muted)] tabular-nums",
                        isRemoved && "bg-rose-500/12 text-rose-500",
                      )}
                    >
                      {row.oldLine ?? ""}
                    </td>
                    <td
                      className={cn(
                        "w-1/2 whitespace-pre-wrap break-all border-r border-[var(--border-subtle)] px-2",
                        isRemoved && "bg-rose-500/10",
                      )}
                    >
                      {oldHtml ? (
                        <span dangerouslySetInnerHTML={{ __html: oldHtml }} />
                      ) : (
                        row.oldText
                      )}
                    </td>
                    <td
                      className={cn(
                        "w-10 select-none border-r border-[var(--border-subtle)] px-2 text-right text-[10px] text-[var(--fg-muted)] tabular-nums",
                        isAdded && "bg-emerald-500/12 text-emerald-500",
                      )}
                    >
                      {row.newLine ?? ""}
                    </td>
                    <td
                      className={cn(
                        "w-1/2 whitespace-pre-wrap break-all px-2",
                        isAdded && "bg-emerald-500/10",
                      )}
                    >
                      {newHtml ? (
                        <span dangerouslySetInnerHTML={{ __html: newHtml }} />
                      ) : (
                        row.newText
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        ) : (
          <div className="p-2">
            {activeFile.rows.map((row, i) => {
              if (row.kind === "hunk") {
                return (
                  <div
                    key={i}
                    className="my-1 rounded bg-indigo-500/10 px-2 py-0.5 text-[10px] text-indigo-400"
                  >
                    {row.oldText}
                  </div>
                );
              }
              return (
                <React.Fragment key={i}>
                  {(row.kind === "removed" || row.kind === "changed") && (
                    <div className="bg-rose-500/12 px-2 text-rose-700 dark:text-rose-300">
                      - {row.oldText}
                    </div>
                  )}
                  {(row.kind === "added" || row.kind === "changed") && (
                    <div className="bg-emerald-500/12 px-2 text-emerald-700 dark:text-emerald-300">
                      + {row.newText}
                    </div>
                  )}
                  {row.kind === "context" && (
                    <div className="px-2 text-[var(--fg-secondary)]">
                      {"  "}
                      {row.newText}
                    </div>
                  )}
                </React.Fragment>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
