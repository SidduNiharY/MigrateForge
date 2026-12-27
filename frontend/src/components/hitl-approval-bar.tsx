"use client";

import * as React from "react";
import {
  CheckCircle2,
  RotateCcw,
  ShieldCheck,
  Undo2,
  XCircle,
} from "lucide-react";
import { Badge, Button, Input } from "@/components/ui/primitives";
import type { ApprovalAction, DependencyWave } from "@/lib/api-types";
import { formatUsd } from "@/lib/utils";

export interface HitlApprovalBarProps {
  wave: DependencyWave;
  submitting: boolean;
  lastIdempotencyKey: string | null;
  onDecision: (
    waveIndex: number,
    action: ApprovalAction,
    reviewerNotes: string | null,
  ) => Promise<void>;
}

export function HitlApprovalBar({
  wave,
  submitting,
  lastIdempotencyKey,
  onDecision,
}: HitlApprovalBarProps) {
  const [notesMode, setNotesMode] = React.useState<"revise" | "reject" | null>(
    null,
  );
  const [notes, setNotes] = React.useState("");

  React.useEffect(() => {
    setNotesMode(null);
    setNotes("");
  }, [wave.wave_index, wave.status]);

  const handleSubmitNotes = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!notesMode) return;
    await onDecision(wave.wave_index, notesMode, notes.trim() || null);
    setNotesMode(null);
    setNotes("");
  };

  if (wave.status === "verified") {
    return (
      <div
        data-testid="hitl-bar-verified"
        className="flex flex-wrap items-center justify-between gap-2 border-t border-emerald-500/30 bg-emerald-500/8 px-3 py-2 text-xs"
      >
        <div className="flex items-center gap-2 text-emerald-700 dark:text-emerald-300">
          <CheckCircle2 className="h-4 w-4" />
          <span className="font-medium">
            Wave {wave.wave_index} PR Approved & Committed
          </span>
          {wave.commit_sha && (
            <Badge variant="emerald" className="font-mono">
              {wave.commit_sha}
            </Badge>
          )}
        </div>
        <div className="flex items-center gap-2 text-[11px] text-[var(--fg-muted)]">
          {lastIdempotencyKey && (
            <span className="font-mono text-[10px]">
              Idempotency-Key: {lastIdempotencyKey}
            </span>
          )}
          <span>FalkorDB bi-temporal state updated</span>
        </div>
      </div>
    );
  }

  if (wave.status === "rejected") {
    return (
      <div
        data-testid="hitl-bar-rejected"
        className="flex flex-wrap items-center justify-between gap-2 border-t border-rose-500/30 bg-rose-500/8 px-3 py-2 text-xs text-rose-700 dark:text-rose-300"
      >
        <div className="flex items-center gap-2">
          <XCircle className="h-4 w-4" />
          <span className="font-medium">
            Wave {wave.wave_index} Rolled Back & Rejected
          </span>
          {wave.reviewer_notes && (
            <span className="text-[11px] opacity-85">
              — &ldquo;{wave.reviewer_notes}&rdquo;
            </span>
          )}
        </div>
        <span className="text-[11px] text-[var(--fg-muted)]">
          Prior approved waves preserved on local branch
        </span>
      </div>
    );
  }

  const canDecide = wave.status === "awaiting_hitl";

  return (
    <div
      data-testid="hitl-approval-bar"
      className="flex flex-col gap-2 border-t border-indigo-500/30 bg-[var(--bg-surface)] px-3 py-2.5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant={canDecide ? "indigo" : "neutral"}>
            HITL Gate · Wave {wave.wave_index}
          </Badge>
          {wave.verification ? (
            <>
              <Badge
                variant={
                  wave.verification.remaining_ast_violations === 0
                    ? "emerald"
                    : "rose"
                }
              >
                <ShieldCheck className="h-3 w-3" />
                AST: {wave.verification.remaining_ast_violations}
              </Badge>
              <Badge
                variant={wave.verification.tests_passed ? "emerald" : "rose"}
              >
                {wave.verification.tests_summary ?? "Tests PASS"}
              </Badge>
              <span className="font-mono text-[11px] text-[var(--fg-muted)] tabular-nums">
                {formatUsd(wave.verification.wave_cost_usd)}
              </span>
            </>
          ) : (
            <span className="text-xs text-[var(--fg-muted)]">
              Waiting for Wave {wave.wave_index} verification to complete...
            </span>
          )}
        </div>

        <div className="flex items-center gap-1.5">
          <Button
            type="button"
            variant="success"
            disabled={!canDecide || submitting}
            data-testid="hitl-approve-btn"
            onClick={() => void onDecision(wave.wave_index, "approve", null)}
          >
            <CheckCircle2 className="h-3.5 w-3.5" />
            Approve Wave PR
          </Button>
          <Button
            type="button"
            variant="amber"
            disabled={!canDecide || submitting}
            data-testid="hitl-revise-btn"
            onClick={() =>
              setNotesMode((m) => (m === "revise" ? null : "revise"))
            }
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Revise Wave
          </Button>
          <Button
            type="button"
            variant="destructive"
            disabled={!canDecide || submitting}
            data-testid="hitl-reject-btn"
            onClick={() =>
              setNotesMode((m) => (m === "reject" ? null : "reject"))
            }
          >
            <Undo2 className="h-3.5 w-3.5" />
            Rollback / Reject
          </Button>
        </div>
      </div>

      {notesMode && (
        <form
          onSubmit={handleSubmitNotes}
          data-testid="hitl-notes-form"
          className="flex items-center gap-2 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-2"
        >
          <Input
            aria-label="Reviewer notes"
            data-testid="hitl-reviewer-notes-input"
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder={
              notesMode === "revise"
                ? "Enter revision feedback for the wave agent (e.g. keep strict prop types, extract hook)..."
                : "Optional rollback reason (prior approved waves stay intact)..."
            }
            autoFocus
            className="flex-1"
          />
          <Button
            type="submit"
            variant={notesMode === "revise" ? "amber" : "destructive"}
            disabled={submitting}
            data-testid="hitl-submit-notes-btn"
          >
            {notesMode === "revise" ? "Send Revision" : "Confirm Rollback"}
          </Button>
          <Button
            type="button"
            variant="ghost"
            onClick={() => setNotesMode(null)}
          >
            Cancel
          </Button>
        </form>
      )}
    </div>
  );
}
