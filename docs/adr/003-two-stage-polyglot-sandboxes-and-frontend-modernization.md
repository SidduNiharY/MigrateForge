# ADR-003: Two-Stage Polyglot Docker Sandboxes & Side-by-Side Frontend Modernization

- **Status:** Accepted
- **Date:** 2026-12-27

## Context
LLM-edited code must be executed and verified with strict isolation (`OWASP ASI05`: zero network access during agent code execution), while supporting arbitrary user repositories and end-to-end visual/behavioral verification of modern web frontends.

## Decision
1. **Two-Stage Polyglot Sandboxes:**
   - **`migrateforge-sandbox:py312`:** Python 3.12 + `uv` + `pytest` + `ruff` + `ty`.
   - **`migrateforge-sandbox:node22-pw`:** Node 22 + `pnpm` + `tsc` + ESLint + Chromium/Playwright.
   - *Stage 1 (Pre-Flight Hydrate):* Deterministically populates dependency caches from lockfiles/presets before any LLM runs.
   - *Stage 2 (Locked Verification):* All LLM-edited builds, tests, static checks, and Playwright E2E runs execute under `--network=none`, `--read-only`, non-root UID, and strict CPU/RAM/PID/timeout caps.
2. **Side-by-Side Frontend Modernization (Track B) with 3-Layer Gate:**
   - Legacy files stay intact while migrated code is generated in `modernized/` (with optional final `cutover` wave).
   - *Hard Gate 1:* `tsc --noEmit`, ESLint, `vite`/`next build`, and Rust `ast-grep` anti-pattern/anti-cheat check.
   - *Hard Gate 2:* Playwright behavioral E2E parity + zero console/hydration errors across both legacy and migrated apps.
   - *Advisory Gate 3:* Desktop + mobile legacy-vs-migrated screenshots and soft visual-diff score surfaced in the HITL approval gate.

## Consequences
- Zero risk of destructive in-place overwrites during frontend migrations.
- Strong security posture without sacrificing real browser E2E verification.
