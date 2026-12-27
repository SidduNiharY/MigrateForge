# ADR-002: Polyglot Rust AST Engine & SCC-Condensed Topological Wave Planner

- **Status:** Accepted
- **Date:** 2026-12-27

## Context
Naive regex find-and-replace corrupts strings, comments, and nested JSX markup, while blind multi-file rewrites break cross-module contracts and produce cyclic ordering deadlocks in legacy repositories.

## Decision
Consolidate parsing, pattern scanning, wave planning, git scope control, and anti-cheat validation into a single static Rust binary (`migrate-repo-mcp` over Streamable HTTP MCP on port `8081`):
1. **Polyglot `tree-sitter` + `ast-grep`:** Native grammars for Python, HTML, CSS, JavaScript, TypeScript, and TSX detect deprecated APIs, DOM/asset bindings, raw DOM leaks, and inline handlers with sub-millisecond precision.
2. **Tarjan SCC + Kahn Wave DAG Planner:**
   - **Track A (In-Place Upgrade):** Condenses cyclic imports into Strongly Connected Components before Kahn topological sorting to emit cycle-safe, leaf-first waves honoring `max_files_per_wave`.
   - **Track B (Frontend Modernization):** Emits dependency-ordered architectural waves (`scaffold` → `logic_state` → `components` → `pages_routes` → optional `cutover`).
3. **Deterministic Anti-Cheat Gate (`verify_wave_diff`):** Enforces wave file-scope boundaries, blocks test deletions, requires zero remaining target AST violations, and rejects newly added `# type: ignore`, `# noqa`, `@ts-ignore`, `@ts-expect-error`, `eslint-disable`, and raw DOM leaks in migrated React/Next.js files.

## Consequences
- One ~15–20 MB binary serves all 6 languages over standard MCP HTTP.
- Eliminates analyzer-silencing cheats and guarantees cycle-safe wave progression.
