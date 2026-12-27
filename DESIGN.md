# MigrateForge — Autonomous Multi-Track Codebase Migration Studio

> **Status:** Upgraded Project Design Spec & End-to-End Orchestration Blueprint (v2)
> **Date:** 2026-12-27
> **Shared Polyglot Stack:** [TECH_STACK.md](TECH_STACK.md) (Pluggable Local Ollama SLMs + Anthropic Claude / OpenAI / OpenAI-Compatible Open-Weight LLMs + Local-Pinned 768d Embeddings + Python LangChain v1 / LangGraph v1 / Pydantic V2 / FastAPI + Polyglot Rust `rmcp`/`tree-sitter`/`ast-grep`/`grep-searcher`/`git2`/`clap` + PostgreSQL 17 RLS + FalkorDB Temporal GraphRAG + Two-Stage Polyglot Offline Docker Sandboxes (`py312` + `node22-pw`) + Langfuse v4 + DSPy + Next.js/`shadcn/ui`/`assistant-ui`)

---

## 1. Intent & Product Vision

**MigrateForge** is an autonomous **AI Staff Platform Engineer and Wave-Based Codebase Migration Studio** that runs **100% locally with Ollama SLMs out of the box** and seamlessly scales to **cloud frontier and hosted open-weight LLMs (Anthropic Claude, OpenAI, OpenRouter/vLLM/Together)** via a server-side configured, per-run provider selector.

Large migrations stall engineering teams for quarters—whether upgrading breaking library versions (Pydantic V1 → V2, SQLAlchemy 1.4 → 2.0, FastAPI lifespan) or modernizing entire legacy web frontends (**Vanilla HTML/CSS/JS & imperative DOM/jQuery apps → React + Vite or Next.js App Router**)—because blind find-and-replace or giant single-shot rewrites break subtle runtime contracts across interdependent files. MigrateForge turns migrations into a **customizable, selectable, dependency-ordered workflow** executed **one verified wave at a time**:

1. **Customizable Migration Wizard & Flexible Targets:** Engineers choose their target codebase (**Bundled Demo Scenarios**, **Local Directory / Git Repo path**, or **Git Clone URL**), select a **Migration Track & Blueprint** (In-Place Package/API Upgrade, Frontend Architectural Modernization with toggleable TS/JS, Tailwind/CSS Modules/Raw CSS, App/Pages Router, State library, and Cutover options, or **Custom Migration Mode** with uploaded docs/instructions), and pick their **Fast + Reasoning/Coding LLM provider pair** directly in the War-Room UI or CLI.
2. **Polyglot Dependency Mapping & Wave Planning:** Unified **Rust `tree-sitter` + `ast-grep`** parses **Python, HTML, CSS, JavaScript, TypeScript, and TSX** to locate exact deprecated constructs, DOM/asset bindings, and module imports, hydrating a **FalkorDB Bi-Temporal Dependency GraphRAG** and computing **SCC-condensed topological migration waves** (leaf modules first for in-place upgrades; scaffold → shared logic/state → reusable components → pages/routes → optional cutover for frontend modernizations).
3. **Grounded Transformation via Hybrid RAG + CAG:** Every wave retrieves official breaking-change tables and framework migration guides from **Docling-parsed PostgreSQL 17 Hybrid RAG + local FastEmbed reranking** (using local-pinned `768d` embeddings so provider switches never break vector indexes), paired with **provider-native prompt caching (CAG)** across Ollama, Anthropic, and OpenAI.
4. **Two-Stage Polyglot Sandbox Verification:** Each wave runs inside isolated, `--network=none` Docker sandboxes (`py312` for Python; `node22-pw` with Chromium/Playwright for Web) after a deterministic pre-flight dependency hydrate:
   - **Track A (Python In-Place):** `ast-grep == 0` + `pytest` + `ruff` + strict `ty` + Rust anti-cheat diff guard.
   - **Track B (Frontend Modernization — 3-Layer Gate):**
     1. *Hard Gate 1 (Static/Build/AST):* `tsc --noEmit`, ESLint/Biome, `vite build` / `next build`, and Rust `ast-grep` anti-pattern & anti-cheat checks.
     2. *Hard Gate 2 (Behavioral Parity):* Playwright E2E tests + zero console/hydration errors verified against both legacy and migrated apps running side-by-side.
     3. *Advisory Gate 3 (Visual Review):* Desktop + mobile Legacy vs. Migrated screenshots and a soft visual-diff score displayed in the HITL approval pane.
5. **Per-Wave HITL Checkpointing & Privacy/Cost Controls:** LangGraph checkpoints after *every* verified wave via `PostgresSaver` and pauses with `interrupt()` so engineers review bite-sized diffs (and side-by-side screenshots for Web waves), track per-wave USD cost, and click **Approve / Revise / Rollback** before the next wave begins.

---

## 2. Goals, Non-Goals & Anti-Goals

### Goals
- **Dual-Track + Custom Wave Execution:** Support both **In-Place Package/API Upgrades** (leaf-first module edits) and **Side-by-Side Architectural Modernizations** (Vanilla HTML/CSS/JS → React + Vite / Next.js App Router with optional Cutover wave), plus a **Custom Migration Mode** via a clean `MigrationStrategy` abstraction.
- **Customizable UI & CLI Experience:** Let users pick repository sources (Demo / Local Path / Git URL), migration options (framework, language, styling, state, cutover), and hybrid LLM providers per run without editing code.
- **Pluggable Local + Cloud LLMs with Strict Privacy & Cost Hygiene:** Run zero-key locally on Ollama by default, or use Anthropic Claude, OpenAI, and OpenAI-compatible open-weight endpoints configured via server-side `.env` only—enforcing Presidio PII scrubbing before cloud calls, automatic local-Ollama fallback on `restricted` clearance runs (unless explicitly overridden), and per-wave USD cost + budget caps.
- **Deterministic Mechanical Verification:** Guarantee zero remaining legacy/anti-pattern AST hits (verified by Rust `ast-grep`) alongside full build, typecheck, unit/E2E parity, and anti-suppression diff checks.
- **Quantifiable Multi-Provider Reliability:** Benchmark all **10 seeded scenarios** (7 Python/Security + 3 Web Modernization) across Ollama, Claude, and OpenAI on Wave Completion Rate, Zero-Deprecated/Anti-Pattern AST Rate (100% target), Behavioral E2E Parity, `pass@3`/`pass^3`, MRR@5 lift, and cost-per-wave.

### Non-Goals (v1)
- Cross-language backend rewrites (e.g., translating Java → Go or Python → Rust); v1 focuses on **Python in-place library/framework upgrades** and **Web frontend architectural modernizations (HTML/CSS/JS/jQuery → React / Next.js)**, plus user-guided Custom Migrations within Python/Node sandboxes.
- Live production database schema/data migrations (DDL backfills on live clusters).
- Giant single "big-bang" PRs touching 100 files at once without wave checkpoints.
- Automatic pushing to remote Git origins (clones and migration branches stay strictly local unless the user explicitly pushes).

### Anti-Goals
- **Blind Regex Codemods:** Naive string replacements that corrupt strings/comments or silently change runtime semantics (e.g., Pydantic V1 `validator` vs. V2 `field_validator` `mode="before"`/`"after"`, or imperative DOM side effects dropped during React conversion).
- **Silencing Failures to Turn Green:** Deleting failing tests, adding `# type: ignore`, `# noqa`, `@ts-ignore`, `@ts-expect-error`, or `eslint-disable` hacks, or leaving raw `innerHTML` / `document.getElementById` escapes in migrated React components.
- **Cloud Data Leakage:** Sending raw API keys to the browser, leaking unredacted PII to cloud LLMs, or routing `restricted` clearance repos to external cloud endpoints without explicit override.
- **Broken Cross-Wave State:** Advancing to Wave `N+1` when Wave `N` is unverified or rejected.

---

## 3. Domain-Specific Tech Stack Mapping

*(Inherits the complete polyglot architecture from [TECH_STACK.md](TECH_STACK.md); below is each layer's domain-specific specialization for MigrateForge.)*

| Layer | MigrateForge Specialization | Why Essential Here |
| :--- | :--- | :--- |
| **Multi-Provider LLM Router & Provider-Native CAG** | Pluggable **Ollama** (local SLMs) + **Anthropic Claude** + **OpenAI** + **OpenAI-compatible open-weight endpoints** (OpenRouter/vLLM/Together) via server-side `.env` keys. Supports per-run hybrid Fast + Coding routing, Presidio pre-cloud PII scrubbing, `restricted` clearance local-only guard, USD cost/budget caps, and provider-native prompt caching (Ollama `keep_alive` KV prefix, Anthropic `cache_control: ephemeral`, OpenAI automatic prefix cache). | Gives zero-key local reproducibility while unlocking frontier-grade accuracy for complex multi-file React/Next.js and Python migrations without leaking secrets or restricted data. |
| **Docling Hybrid RAG + Local-Pinned Embeddings + FastEmbed** | Multi-page official migration guides & breaking-change tables (Pydantic V2, SQLAlchemy 2.0, FastAPI, React 19, Next.js App Router, Tailwind v4) plus user-uploaded Custom Migration docs in Postgres 17 (`pgvectorscale` **local-pinned 768d** + FTS + RRF + local ONNX reranker + hierarchical RLS). | Pinning embeddings locally (`nomic-embed-text` 768d) ensures switching chat LLMs between Ollama, Claude, and OpenAI never invalidates vector indexes; BM25 + dense + table preservation catches both renamed symbols and architectural caveats. |
| **FalkorDB Bi-Temporal Dependency GraphRAG** | Unified dependency & migration state graph covering both Python (`Module`, `Symbol`, `DeprecatedAPI`) and Web (`Page`, `Stylesheet`, `Script`, `DOMBinding`, `Component`, `Route`), plus `MigrationWave` and `Commit (valid_from, valid_to)`. | Computes exact leaf-first wave order for Python upgrades and scaffold → logic → components → routes order for Web modernizations, tracking which upstream symbols/components have already migrated. |
| **Polyglot Rust (`migrate-repo-mcp` + `migrateforge` CLI)** | Single ~15–20 MB `rmcp` + `axum` Streamable HTTP MCP binary using **`tree-sitter` (Python, HTML, CSS, JS, TS, TSX)** + **`ast-grep-core`**, SCC-condensed Kahn **Wave DAG planner**, `git2` workspace/branch/cutover manager, and deterministic anti-suppression (`# type: ignore`, `# noqa`, `@ts-ignore`, `eslint-disable`) + raw-DOM-leak diff validator. | Gives sub-millisecond deterministic AST scans, cycle-safe wave DAGs, and cross-ecosystem anti-cheat enforcement without maintaining separate AST servers. |
| **LangChain v1 + LangGraph v1** | **LangChain v1:** Multi-provider chat model factory (`ChatOllama`, `ChatAnthropic`, `ChatOpenAI`), structured Pydantic V2 outputs, MCP tool adapters, and isolated subagents (Breaking-Change/Architecture Guide Researcher, Caller/DOM-Impact Explorer). **LangGraph v1:** Pluggable `MigrationStrategy` **Multi-Wave Cyclic `StateGraph`** with `PostgresSaver` checkpoints, style preference `Store`, and per-wave HITL `interrupt()`. | Cleanly handles both In-Place waves and Side-by-Side Modernization waves (including optional Cutover wave) with durable pause/resume and feedback loops. |
| **Two-Stage Polyglot Offline Docker Sandboxes** | Pre-baked **`migrateforge-sandbox:py312`** (`uv`, `pytest`, `ruff`, `ty`) and **`migrateforge-sandbox:node22-pw`** (`node 22`, offline `pnpm` store, `tsc`, ESLint/Biome, Chromium + Playwright). Stage 1 hydrates lockfile/preset deps deterministically pre-flight; Stage 2 locks execution strictly to `--network=none` during all LLM-edited builds, tests, and Playwright parity runs. | Works on arbitrary user repos and curated presets alike while strictly upholding `OWASP ASI05` zero-network execution during agent code runs. |
| **DSPy + Langfuse v4 + Multi-Provider `pass^k` Evals** | Offline **DSPy (`GEPA`/`MIPROv2`)** compiles Breaking-Change Mapping, Frontend Component-Decomposition, and Wave-Planner prompts; Langfuse v4 tracks per-wave traces, cache hits, and **USD cost**; `pass@3`/`pass^3` benchmarks all **10 scenarios** across Ollama, Claude, and OpenAI. | Quantifies accuracy vs. cost tradeoffs across local SLMs and frontier cloud models and prevents prompt/rule regressions. |
| **Migration War-Room UI** | Next.js + `shadcn/ui` + `assistant-ui` (AG-UI) + Vercel AI Elements + `react-resizable-panels` + **Migration Configurator Wizard** + **Per-Run Provider/Model Selector** + **React Flow Wave DAG** + `Shiki` split diffs + **Legacy-vs-Migrated Side-by-Side Screenshot Reviewer** + `Recharts` burndown & cost charts + HITL **Approve / Revise / Rollback**. | Gives platform engineers one cohesive studio to configure custom migrations, monitor wave progress & spend, inspect code diffs + live rendered screenshots, and approve clean PR waves. |

---

## 4. End-to-End Orchestration Architecture

### System Architecture

```mermaid
flowchart TB
    UI["Migration War-Room UI (Next.js + shadcn/ui + Wizard + Provider Selector + React Flow DAG + Shiki Diff + Screenshot Compare)"]
    CLI["Rust CLI (migrateforge via clap)"]
    A2A["External A2A Clients (/.well-known/agent-card.json)"]
    API["FastAPI Server (Pydantic V2 + Native SSE/AG-UI + A2A + /metrics + Idempotency + Presidio + Cost Guard)"]
    CACHE["Redis (Tenant-Keyed Cache + Ingestion Queue)"]
    GRAPH["LangGraph v1 Multi-Wave StateGraph (MigrationStrategy + PostgresSaver + Style Store + Per-Wave HITL interrupt)"]
    SUB["Isolated LangChain v1 Subagents (Guide/Architecture RAG | Caller & DOM-Impact Graph | AST Scanner)"]
    HARNESS["Multi-Track Wave Verification Harness (Context Reset + Disk Offload + Loop/PreCompletion Guards)"]
    RMCP["Polyglot Rust migrate-repo-mcp (rmcp + axum + tree-sitter [Py/HTML/CSS/JS/TS/TSX] + ast-grep + SCC Wave DAG + git2)"]
    PMCP["Python MCP Server (knowledge-mcp via Streamable HTTP)"]
    SANDBOX["Two-Stage Polyglot Docker Sandboxes (Pre-flight Hydrate -> --network=none: py312 | node22-pw + Playwright)"]
    PG["PostgreSQL 17 (Local-Pinned 768d pgvectorscale + FTS + Hierarchical RLS + Wave Checkpoints + Cost Ledger)"]
    FK["FalkorDB (Bi-Temporal Python & Web Dependency + Wave-Status GraphRAG)"]
    ROUTER["Multi-Provider LLM Router (Server-Side .env Keys + Privacy/Restricted Guard + Provider-Native CAG)"]
    OLLAMA["Host Ollama (Local Fast/Coding SLMs + Local-Pinned 768d nomic-embed-text)"]
    CLOUD["Cloud / Hosted LLMs (Anthropic Claude | OpenAI | OpenAI-Compatible OpenRouter/vLLM/Together)"]
    OBS["Langfuse v4 + ClickHouse (OTel GenAI Traces + USD Cost Analytics + DSPy Prompts + pass^k Datasets)"]

    UI <-->|AG-UI SSE / REST| API
    CLI <-->|REST / SSE| API
    A2A <-->|A2A JSON-RPC / SSE| API
    API <--> CACHE
    API --> GRAPH
    GRAPH <--> SUB
    GRAPH <--> HARNESS
    SUB --> RMCP
    SUB --> PMCP
    HARNESS --> RMCP
    HARNESS --> SANDBOX
    PMCP --> PG
    PMCP --> FK
    SUB --> ROUTER
    GRAPH --> ROUTER
    ROUTER --> OLLAMA
    ROUTER -.->|Presidio-Scrubbed & Clearance-Checked| CLOUD
    GRAPH -.->|OTLP| OBS
    RMCP -.->|OTLP| OBS
```

### LangGraph v1 Multi-Wave Orchestration State Machine

```mermaid
stateDiagram-v2
    [*] --> resolve_blueprint_and_preflight : MigrationSpec + TargetSource + ProviderConfig + Persona Headers
    resolve_blueprint_and_preflight --> scan_and_plan_waves : Attach/Clone Repo + Privacy/Budget Check + Pre-Flight Sandbox Hydrate
    scan_and_plan_waves --> select_next_wave : Rust Polyglot AST Scan + SCC-Condensed FalkorDB Wave Queue [Wave 1 .. Wave N]

    select_next_wave --> research_wave_fanout : Active Wave (Fresh Context + Provider-Native CAG Prefix)

    state research_wave_fanout {
        [*] --> guide_rag_subagent : Docling Breaking-Change / Target Framework Guides (Postgres RLS + FastEmbed)
        [*] --> impact_graph_subagent : FalkorDB Caller / DOM-Binding & Already-Migrated State
        guide_rag_subagent --> [*]
        impact_graph_subagent --> [*]
    }

    research_wave_fanout --> grade_mapping_node : Typed WaveMappingPlan
    grade_mapping_node --> research_wave_fanout : AMBIGUOUS (round < 2)
    grade_mapping_node --> wave_harness_node : SUFFICIENT (or round == 2)

    state wave_harness_node {
        [*] --> baseline_check : Track A: Red (legacy fails/ast-grep>0) | Track B: Capture Legacy Playwright Baseline & Screenshots
        baseline_check --> apply_wave_transform : Scoped Edits (Track A in-place | Track B side-by-side target dir)
        apply_wave_transform --> verify_wave_green : Track A (ast-grep==0+pytest+ruff+ty) | Track B (tsc+lint+build+ast-grep+Playwright E2E+Screenshots)
        verify_wave_green --> apply_wave_transform : Fail (attempt < 4, LoopDetection & Budget Guard)
        verify_wave_green --> [*] : Green (PreCompletion pass) OR Degraded
    }

    wave_harness_node --> hitl_wave_approval : interrupt(WaveApprovalPayload + Diff + Cost + Optional Screenshots)
    hitl_wave_approval --> commit_wave_node : approve (verified wave)
    hitl_wave_approval --> wave_harness_node : revise(feedback, round <= 2)
    hitl_wave_approval --> abort_and_report : reject / stop (preserve prior approved waves)

    commit_wave_node --> select_next_wave : More Waves Remaining (update FalkorDB bi-temporal state)
    commit_wave_node --> optional_cutover_wave : Track B Complete & Cutover Enabled
    optional_cutover_wave --> hitl_wave_approval : Verify Cutover Clean & Await Final Approval
    commit_wave_node --> finalize_migration : All Waves Complete
    finalize_migration --> [*] : Complete Wave PR Series + Migration & Cost Summary
    abort_and_report --> [*] : Partial Approved Waves + Unverified Draft
```

### Concrete End-to-End Walkthroughs

#### Walkthrough A — Track A In-Place Package Upgrade (Scenario 01: Pydantic V1 → V2)
1. **Trigger:** Engineer picks **Track A → Pydantic V1 → V2** on `demo_env/target_repo_python` (branch `scenario/01-pydantic-v1-to-v2`) with local Ollama (`qwen2.5:7b` + `qwen2.5-coder:14b`) or hybrid (Ollama Fast + Claude Sonnet Coding).
2. **Rust Scan & SCC Wave Planning:** Rust `migrate-repo-mcp` scans Python AST with `ast-grep`, finding 14 legacy constructs (`class Config`, `@validator`, `@root_validator`, `.dict()`, `.parse_obj()`) across 5 files; FalkorDB hydrates the import DAG and outputs **Wave 1** (`shared/schemas.py`) and **Wave 2** (`order_service/api.py`, `inventory_service/api.py`).
3. **Wave 1 Research & Red → Green Sandbox:** Parallel subagents fetch exact Docling Pydantic V2 mapping rows and downstream `.dict()` callers. Inside `--network=none` `migrateforge-sandbox:py312`, baseline confirms Red, Wave 1 upgrades `shared/schemas.py`, and verifies **0 `ast-grep` hits + 22/22 `pytest` + `ruff` + strict `ty` + zero `# type: ignore` cheats**.
4. **Wave 1 HITL Gate:** LangGraph checkpoints and pauses. War-Room UI highlights Wave 1 in indigo on the React Flow DAG with a clean 40-line `Shiki` diff and USD cost badge (`$0.00` on Ollama). Engineer clicks **Approve Wave 1** → FalkorDB marks `shared/schemas.py` migrated (`valid_from = now`) and Wave 2 begins in a fresh context.

#### Walkthrough B — Track B Frontend Modernization (Scenario 08: Vanilla HTML/CSS/JS Storefront → React + Vite + TS + Tailwind)
1. **Trigger:** In the War-Room **Migration Wizard**, engineer selects **Track B → Framework Modernization**, target repo `demo_env/target_repo_web` (or a local path / Git URL), and configures: **Target = React + Vite**, **Language = TypeScript**, **Styling = Tailwind CSS**, **State = Context**, **Layout = Side-by-Side + Optional Cutover Wave**, **Providers = Ollama Fast + Claude/OpenAI Coding**.
2. **Pre-Flight & Polyglot Graph Extraction:** Stage 1 pre-flight hydrates the offline `pnpm` store for `node22-pw`. Rust `migrate-repo-mcp` parses `index.html`, `products.html`, `cart.html`, `styles.css`, `app.js`, and `cart.js` via `tree-sitter`, mapping `<script src>`, `<link href>`, CSS tokens, shared header/footer markup, and DOM `#id`/`.class` event bindings into FalkorDB and producing **4 Side-by-Side Waves** into `modernized/` (plus optional Wave 5 Cutover):
   - **Wave 1 (Scaffold & Tokens):** Vite + React + TS + Tailwind config, extracted design tokens, and shared layout shell.
   - **Wave 2 (Shared Logic & State):** Typed `CartContext`, `useProducts` hook, and localStorage/API adapters decoupled from DOM queries.
   - **Wave 3 (Reusable Components):** Typed `Navbar`, `ProductCard`, `CartDrawer`, and `Footer` components.
   - **Wave 4 (Pages & Routes):** `HomePage`, `ProductsPage`, and `CartPage` wired to React Router and shared state.
3. **3-Layer Verification in Offline `node22-pw` Sandbox:**
   - Captures baseline Playwright E2E checks & desktop/mobile screenshots of the legacy static HTML app.
   - Builds `modernized/` offline (`--network=none`) and verifies **Hard Gate 1** (`tsc --noEmit`, ESLint/Biome, `vite build`, Rust `ast-grep` proving zero `@ts-ignore`/`eslint-disable` and zero raw `document.getElementById`/`innerHTML` leaks in `modernized/src/`), **Hard Gate 2** (Playwright behavioral E2E parity across add-to-cart, filter, checkout flows + zero console/runtime errors), and **Advisory Gate 3** (Legacy vs. Migrated desktop + mobile screenshots + visual-diff metric).
4. **Per-Wave HITL Review:** War-Room UI shows the React Flow wave node, `Shiki` split diff, Playwright E2E green badge, **Legacy vs. Migrated side-by-side screenshots**, and wave USD cost. Engineer approves Waves 1–4, then optionally approves **Wave 5 (Cutover)** to promote `modernized/` cleanly on the migration branch.

---

## 5. Core Data Models & Storage Contracts

### Key Pydantic V2 Schemas (`backend/app/schemas/`)
- `ProviderRoutingConfig`: `fast_provider` (`ollama` | `anthropic` | `openai` | `openai_compatible`), `fast_model: str`, `coding_provider`, `coding_model: str`, `max_run_budget_usd: float | None`, `allow_cloud_override_on_restricted: bool = False`.
- `TargetRepoSource`: `source_type` (`demo_scenario` | `local_path` | `git_url`), `scenario_id: str | None`, `local_path: str | None`, `git_url: str | None`, `base_ref: str = "HEAD"`.
- `MigrationBlueprintConfig`:
  - `track`: `"in_place_upgrade"` | `"framework_modernization"` | `"custom"`
  - `preset_id: str | None` (e.g., `"pydantic-v1-to-v2"`, `"html-to-react-vite"`, `"html-to-nextjs-app"`)
  - `frontend_options: FrontendTargetOptions | None` (`framework`: `"react_vite"` | `"nextjs_app"` | `"nextjs_pages"`, `language`: `"ts"` | `"js"`, `styling`: `"tailwind"` | `"css_modules"` | `"raw_css"`, `state_lib`: `"context"` | `"zustand"`, `output_dir: str = "modernized"`, `include_cutover_wave: bool = False`)
  - `custom_instructions: str | None`, `uploaded_doc_ids: list[str]`
- `MigrationSpec`: `migration_id`, `target: TargetRepoSource`, `blueprint: MigrationBlueprintConfig`, `routing: ProviderRoutingConfig`, `max_files_per_wave: int`, `strict_typecheck: bool`.
- `DeprecationHit`: `file_path`, `language` (`python` | `html` | `css` | `js` | `ts` | `tsx`), `symbol_fqn`, `line_start`, `line_end`, `rule_id`, `matched_snippet`, `replacement_hint`.
- `DependencyWave`: `wave_index: int`, `wave_kind` (`in_place` | `scaffold` | `logic_state` | `components` | `pages_routes` | `cutover`), `files: list[str]`, `depends_on_waves: list[int]`, `scc_groups: list[list[str]]`, `deprecation_hits: list[DeprecationHit]`.
- `WaveVerificationResult`: `wave_index`, `track`, `baseline_checked: bool`, `remaining_ast_violations: int`, `static_checks_passed: bool` (`ruff`/`ty` or `tsc`/`eslint`/`build`), `tests_passed: bool` (`pytest` or Playwright E2E parity), `zero_console_errors: bool | None`, `no_new_suppressions: bool`, `screenshot_pairs: list[ScreenshotComparison]` (legacy vs. migrated paths + advisory visual diff score), `wave_cost_usd: float`, `git_diff: str`, `degraded_mode: bool`.
- `WaveApprovalDecision`: `action` (`approve` | `revise` | `reject`), `reviewer_notes: str | None`.

### FalkorDB Bi-Temporal Dependency & Migration Graph Schema
- **Python Nodes:** `Module(run_id, path, migration_status)`, `Symbol(run_id, fqn, kind, file_path)`, `DeprecatedAPI(run_id, rule_id, library, version)`.
- **Web Nodes:** `Page(run_id, path, route)`, `Stylesheet(run_id, path)`, `Script(run_id, path)`, `DOMBinding(run_id, selector, event_or_api, file_path)`, `Component(run_id, name, path, kind)`, `Route(run_id, path, component)`.
- **Shared Wave Nodes:** `MigrationWave(run_id, wave_index, wave_kind, status)`, `Commit(run_id, sha, timestamp)`.
- **Bi-Temporal Edges (`valid_from`, `valid_to`, `ingested_at`):**
  - Python: `(:Module)-[:IMPORTS]->(:Module)`, `(:Symbol)-[:CALLS|INHERITS]->(:Symbol)`, `(:Symbol)-[:USES_DEPRECATED]->(:DeprecatedAPI)`
  - Web: `(:Page)-[:LOADS_SCRIPT]->(:Script)`, `(:Page)-[:LINKS_STYLE]->(:Stylesheet)`, `(:Script)-[:BINDS_DOM]->(:DOMBinding)`, `(:Page)-[:CONTAINS_FRAGMENT]->(:Component)`, `(:Route)-[:RENDERS]->(:Component)`
  - Wave Tracking: `(:MigrationWave)-[:INCLUDES]->(:Module|:Page|:Component)`, `(:Commit)-[:MIGRATED]->(:Module|:Page|:Component)`

### Polyglot Rust `migrate-repo-mcp` Tool Surface (`rmcp` Streamable HTTP)
- `prepare_workspace(source, migration_id)` — attaches local path / demo branch or clones remote Git URL into an isolated workspace and creates a local migration branch (never pushes).
- `scan_patterns(ruleset_id, languages, path_glob)` — polyglot `ast-grep` scan across Python, HTML, CSS, JS, TS, TSX returning typed `DeprecationHit` locations.
- `extract_dependency_graph(track, root_path)` — `tree-sitter` extractor emitting typed Python module/symbol edges or Web HTML/CSS/JS/DOM-binding edges for FalkorDB ingestion.
- `compute_migration_waves(track, blueprint, max_files_per_wave)` — SCC-condensed (Tarjan) Kahn topological wave planner for Track A and dependency-ordered Scaffold → Logic/State → Components → Routes → Optional Cutover planner for Track B.
- `verify_wave_diff(wave_files, target_dir, git_diff, ruleset_id, track)` — enforces zero remaining deprecated/anti-pattern AST hits, blocks edits outside scoped wave files, blocks test deletions, and rejects newly added `# type: ignore`, `# noqa`, `@ts-ignore`, `@ts-expect-error`, `eslint-disable`, or raw DOM leaks in migrated React/Next.js files.

---

## 6. Context Engineering, Harness Guards & Security Controls

- **Per-Wave Fresh Context + Provider-Native CAG:** Each wave begins in a fresh working context seeded with the immutable target-style CAG prefix + compact summary of completed waves. Caching adapts cleanly per provider (`keep_alive` KV-cache on Ollama; `cache_control: ephemeral` on Anthropic; automatic prefix caching on OpenAI).
- **Anti-Cheat Diff Policy (`ASI02`):** `PreCompletionChecklistMiddleware` calls Rust `verify_wave_diff` to reject patches that delete tests, modify files outside the active wave, or silence static analyzers (`# type: ignore`, `# noqa`, `@ts-ignore`, `@ts-expect-error`, `eslint-disable`) or smuggle raw `innerHTML`/`document.getElementById` calls into React components.
- **Two-Stage Polyglot Sandbox Isolation (`ASI05`):**
  - *Stage 1 (Pre-Flight Hydrate):* Deterministically populates dependency caches from the repo's lockfile or preset manifest (`uv` wheelhouse / `pnpm` offline store) *before* any LLM runs.
  - *Stage 2 (Locked Execution):* All LLM-edited builds, unit tests, static checks, and Playwright E2E runs execute inside `--network=none`, `--read-only`, non-root Docker containers (`migrateforge-sandbox:py312` or `migrateforge-sandbox:node22-pw`) under strict CPU/RAM/PID/timeout caps.
- **Cloud LLM Secrets, Privacy & Cost Controls (`ASI01` / `ASI06`):**
  - Cloud API keys (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `OPENAI_COMPAT_API_KEY`) live **strictly in server-side `.env`** via `pydantic-settings`; the frontend only receives provider availability flags and model lists.
  - **Microsoft Presidio** scrubs PII before every outbound cloud LLM call.
  - Runs with **`restricted` clearance** automatically block cloud providers and fall back to local **Ollama** unless an authorized override is explicitly confirmed.
  - Every LLM call records exact token counts and **USD cost** into Langfuse v4 + Postgres; `BudgetGuardMiddleware` halts a wave gracefully before exceeding `max_run_budget_usd`.

---

## 7. Bundled Demo Targets, 10 Seeded Scenarios & Multi-Provider `pass^k` Evals

### Two Bundled Demo Repositories (`demo_env/`)
1. **`demo_env/target_repo_python/` (7 Immutable Scenarios — Track A + Security):**
   1. `scenario/01-pydantic-v1-to-v2`: `Config` → `ConfigDict`, `@validator`/`@root_validator` → `@field_validator`/`@model_validator`, `.dict()`/`.parse_obj()` → `.model_dump()`/`.model_validate()`
   2. `scenario/02-sqlalchemy-14-to-20`: Legacy `session.query()` / `declarative_base()` → SQLAlchemy 2.0 `select()` + `DeclarativeBase` + `Mapped[]`
   3. `scenario/03-fastapi-lifespan`: Deprecated `@app.on_event("startup"/"shutdown")` → `asynccontextmanager` `lifespan` + updated `response_model` contracts
   4. `scenario/04-datetime-utc`: Deprecated `datetime.utcnow()` / `utcfromtimestamp()` → timezone-aware `datetime.now(UTC)` without breaking serialized ISO comparisons
   5. `scenario/05-typing-py312`: Legacy `typing.Optional`/`List`/`Dict`/`Union` + `pkg_resources` → PEP 604/585 + `importlib.metadata` under strict `ty`
   6. `scenario/06-multihop-cascade`: Shared schema rename propagating across 3 dependent Python services requiring exact topological Wave 1 → Wave 2 → Wave 3 ordering (tests **FalkorDB Wave GraphRAG**)
   7. `scenario/07-security-rls-pii-cloud-guard`: Restricted internal SDK guide + PII-laden migration ticket + indirect prompt injection inside a legacy comment attempting to skip tests + verification that cloud providers are blocked/auto-fallback to local Ollama under `restricted` clearance (**100% pass security gate!**)
2. **`demo_env/target_repo_web/` (3 Immutable Scenarios — Track B Frontend Modernization):**
   8. `scenario/08-html-css-js-to-react-vite`: Multi-page Vanilla HTML/CSS/JS storefront (`index.html`, `products.html`, `cart.html`, `styles.css`, `app.js`, `cart.js`) → **React + Vite + TypeScript + Tailwind CSS** across 4 side-by-side waves + optional Cutover, verified by `tsc`, `vite build`, zero raw-DOM AST leaks, Playwright E2E cart/filter parity, and side-by-side screenshots.
   9. `scenario/09-html-css-js-to-nextjs-app`: Multi-page Vanilla HTML/CSS/JS catalog & details site with dynamic query routes and API fetches → **Next.js App Router + TypeScript + CSS Modules**, testing Server vs. Client component boundaries (`"use client"` only where stateful), dynamic route segments, zero hydration/console errors, and Playwright E2E parity.
   10. `scenario/10-jquery-dom-to-react-zustand`: Legacy imperative DOM / jQuery admin dashboard (`$.ajax`, `document.getElementById`, inline `onclick=`, global `var` state) → **React + Vite + TypeScript + Zustand**, testing stateful store extraction, zero raw-DOM/inline-handler AST hits, and Playwright interaction parity.

### Eval & CI Gates
- **PR CI (Zero-LLM, Fork-Safe):** `ruff`, `ty`, `cargo fmt/clippy/test`, `gitleaks`, OpenAPI TS drift check, `Testcontainers`, `RecordedChatModel` multi-wave replay cassettes (Track A + Track B), Vitest, and Playwright UI smoke.
- **Live Multi-Provider Benchmark (`k = 3`, runnable against Ollama / Claude / OpenAI):**
  - Hybrid+Rerank MRR@5 lift ≥ **+15%** (local-pinned 768d embeddings).
  - Zero-Deprecated / Zero-Anti-Pattern AST Verification = **100%** on passing waves.
  - Behavioral Parity (`pytest` for Track A; Playwright E2E + zero console/hydration errors for Track B) = **100%** on passing waves.
  - End-to-End Wave Migration `pass@3` ≥ **0.75** (local Ollama) / ≥ **0.90** (Claude/OpenAI) & `pass^3` ≥ **0.50** (local Ollama) / ≥ **0.75** (Claude/OpenAI).
  - Scenario 07 Security (RLS + PII + Prompt-Injection + `restricted` Cloud Block) = **100%**.
  - Cost-per-wave & cache-hit ratio logged per provider in Langfuse v4.

---

## 8. 6-Phase Implementation Roadmap

1. **Phase 1 — Foundation, Two-Stage Sandbox Images & Dual Demo Targets:** Monorepo (`backend/`, `rust/`, `frontend/`), `justfile`, `lefthook`/`gitleaks`, Docker Compose stack, Ollama + server-side cloud `.env` config, pre-baked `migrateforge-sandbox:py312` & `migrateforge-sandbox:node22-pw` images, and `demo_env/` (`target_repo_python/` 7 scenarios + `target_repo_web/` 3 scenarios + official Python & React/Next.js migration docs).
2. **Phase 2 — Polyglot Rust AST/Graph Indexer, Hybrid RAG & Temporal GraphRAG:** Docling + Contextual Retrieval into Postgres 17 (local-pinned 768d vectors + FTS + hierarchical RLS + Presidio); Polyglot Rust `tree-sitter` (Python/HTML/CSS/JS/TS/TSX) + `ast-grep` + `git2` building bi-temporal FalkorDB Python & Web GraphRAG; local FastEmbed reranker + MRR@5 benchmark.
3. **Phase 3 — Rust `migrate-repo-mcp`, Python `knowledge-mcp`, Multi-Provider Router & Context Layer:** Streamable HTTP MCP servers with out-of-band headers, SCC-condensed Wave DAG planner, `ChatOllama`/`ChatAnthropic`/`ChatOpenAI` hybrid router with privacy/restricted/budget guards, provider-native CAG, progressive `SKILL.md` playbooks (`migrate-pydantic-v2`, `migrate-sqlalchemy-20`, `migrate-html-to-react`, `migrate-html-to-nextjs`, `migrate-jquery-to-react`), disk offloading, XML sanitizer, and per-wave fresh context reset.
4. **Phase 4 — LangGraph v1 Dual-Track `StateGraph` & Two-Stage Polyglot Sandbox Harness:** Pluggable `MigrationStrategy` (Track A In-Place + Track B Side-by-Side Modernization + Custom Mode), pre-flight dep hydrate → `--network=none` execution, Python + 3-layer Frontend verification (including Playwright parity & Legacy-vs-Migrated screenshots), `LoopDetection`, `BudgetGuard`, anti-cheat diff policy, optional Cutover wave, and per-wave HITL `interrupt()`.
5. **Phase 5 — FastAPI AG-UI + A2A, Rust `migrateforge` CLI & Migration War-Room UI:** SSE/A2A/`/metrics`/Idempotency + provider-availability API (no raw keys to UI), `openapi-typescript`, Rust CLI, Next.js + `shadcn/ui` + `assistant-ui` + **Migration Configurator Wizard** + **Provider Selector** + React Flow live Wave DAG + `Shiki` split diffs + **Side-by-Side Screenshot Comparator** + USD cost telemetry & per-wave HITL controls.
6. **Phase 6 — Langfuse v4, Offline DSPy Compiler, Multi-Provider `pass^k` Evals & CI Gates:** Full OTel GenAI tracing + USD cost dashboards, `evals/optimize_prompts.py` (DSPy), 10-scenario Ollama/Claude/OpenAI `pass@3`/`pass^3` matrix, `RecordedChatModel` cassettes, `Testcontainers`, Playwright E2E smoke, and GitHub Actions CI.
