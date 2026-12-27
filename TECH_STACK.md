# MigrateForge — Complete Technology Stack & Engineering Rationale

> **Project:** MigrateForge — Autonomous Multi-Track Codebase Migration Studio
> **Architecture:** Local-First + Cloud-Scalable Polyglot Flagship (**Python** AI Core + **Rust** Polyglot AST/Wave-DAG Engine + **TypeScript** Migration War-Room UI) — **Zero-Key Local Ollama Default + Pluggable Claude / OpenAI / OpenAI-Compatible Open-Weight LLMs**
> **Design Spec:** [DESIGN.md](DESIGN.md)

---

## Polyglot Split at a Glance

| Language / Runtime | What It Owns | Why This Language |
| :--- | :--- | :--- |
| **Python 3.12+** (`backend/`, `evals/`) | AI orchestration (**LangChain v1 + LangGraph v1** multi-track wave loop), **Pydantic V2** migration & blueprint contracts, multi-provider LLM router (`Ollama` + `Anthropic` + `OpenAI` + `OpenAI-compatible`) with privacy & USD budget guards, **FastAPI** SSE/AG-UI/A2A server, Docling guide ETL, Presidio PII redaction, offline **DSPy** prompt compilation, and multi-provider `pass^k` evals. | Unmatched AI/ML, multi-provider LangChain/LangGraph, PDF table-parsing, and evaluation ecosystem. |
| **Rust** (`rust/`) | Unified **`migrate-repo-mcp`** Streamable HTTP MCP server (`rmcp` + `axum` + `tokio`), parallel **`tree-sitter`** (`python`, `html`, `css`, `javascript`, `typescript`/TSX) + **`ast-grep-core`** deprecation & anti-pattern scanning, **SCC-condensed Kahn Wave DAG planner**, `git2` workspace clone/branch/cutover control, anti-suppression & raw-DOM-leak diff validators, and **`migrateforge` CLI** (`clap`). | Deterministic, sub-millisecond polyglot AST audits and cycle-safe wave sorting compiled into a single ~15–20 MB static binary speaking standard MCP HTTP. |
| **TypeScript** (`frontend/`) | **Next.js (App Router)** Migration War-Room Studio with **`shadcn/ui`**, **`assistant-ui`** (AG-UI), **Selectable Migration Configurator Wizard**, **Per-Run Provider/Model Selector**, **React Flow** color-coded Wave DAG, **`Shiki`** split diff viewer, **Legacy-vs-Migrated Screenshot Comparator**, **Recharts** wave progress & USD cost charts, **Zod v4**, and auto-generated **OpenAPI** contracts. | Rich interactive customization, visual diff/screenshot review, and end-to-end static type safety. |

---

## 1. AI Orchestration, Validation & Prompt Optimization

| Technology | Role in MigrateForge | Why We Use It (What Breaks Without It) | Boundary / Why Not Alternatives |
| :--- | :--- | :--- | :--- |
| **Pydantic V2** (`pydantic-core` Rust + `jiter`) | Single source of truth for `MigrationSpec`, `MigrationBlueprintConfig`, `ProviderRoutingConfig`, `TargetRepoSource`, `DeprecationHit`, `DependencyWave`, `WaveVerificationResult`, `WaveApprovalDecision`, and FastAPI DTOs. | Guarantees strict JSON Schema Draft 2020-12 contracts across customizable UI wizard options, multi-provider structured outputs, and per-wave HITL approvals. | Native backbone across FastAPI, LangChain v1, LangGraph v1, and MCP Python SDKs. |
| **LangChain v1** (`langchain`, `langchain-core`, `langchain-ollama`, `langchain-anthropic`, `langchain-openai`, `langchain-mcp-adapters`) | **Multi-Provider Model, Tool, Middleware & Specialist Sub-Agent Layer:** Unified factory for `ChatOllama`, `ChatAnthropic`, `ChatOpenAI` (including OpenAI-compatible `base_url` endpoints like OpenRouter/vLLM/Together), Standard Content Blocks, `.with_structured_output()`, MCP-to-`BaseTool` adapters, cost/privacy middleware, and isolated `create_agent` subagents (Breaking-Change/Architecture Guide Researcher, Caller/DOM-Impact Explorer). | Normalizes local Ollama SLMs and frontier cloud APIs behind one clean runtime interface without duplicating subagent or tool-binding boilerplate. | Does **not** manage the outer multi-wave state machine, wave checkpointing, or per-wave HITL pauses. |
| **LangGraph v1** (`langgraph`, `langgraph-checkpoint-postgres`) | **Top-Level Multi-Track Cyclic Workflow, Persistence & HITL Runtime:** Pluggable `MigrationStrategy` `StateGraph` (Track A In-Place Upgrades + Track B Side-by-Side Modernization + Custom Mode + optional Cutover wave), durable `PostgresSaver` checkpointing after *every* wave, team style preference `Store`, and per-wave `interrupt()` / `Command(resume=...)` PR gates. | Multi-wave migrations require durable wave-by-wave checkpoints, rollback/revise loops, and human approval between waves so Wave `N+1` never starts on an unverified Wave `N`. | Does **not** duplicate LLM normalization or MCP translation; avoids stacking CrewAI, LlamaIndex, or AutoGen. |
| **DSPy** (`MIPROv2` / `GEPA`) | **Offline Prompt Compiler (`evals/optimize_prompts.py`):** Compiles Breaking-Change Mapping, HTML→React Component Decomposition, and Wave-Planner prompts against the 10 seeded scenarios across local Ollama and cloud models, exporting versioned prompts to LangChain/Langfuse. | Lifts both local 7B–14B Ollama accuracy and frontier model consistency on subtle rewrites (Pydantic V2 validator modes, Next.js Server/Client splits) with zero runtime overhead. | Strictly **offline** outside live serving loops. |

---

## 2. Multi-Provider Serving, Routing & All 4 Retrieval Architectures

| Technology / Pattern | Role in MigrateForge | Why We Use It (What Breaks Without It) |
| :--- | :--- | :--- |
| **Pluggable Local + Cloud LLM Serving** (**Ollama** + **Anthropic Claude** + **OpenAI** + **OpenAI-Compatible Open-Weight APIs**) | **Per-Run Hybrid Two-Tier Routing (UI + CLI + `.env` defaults):**<br>• **Local Ollama Default (Zero API Keys):** Fast `qwen2.5:7b` + Coding `qwen2.5-coder:14b` (plus 16 GB `OLLAMA_PROFILE=lite`: `qwen2.5:3b` + `qwen2.5-coder:7b`).<br>• **Cloud Frontier & Open-Weight Providers:** Anthropic Claude (e.g., Haiku fast / Sonnet coding), OpenAI (e.g., mini fast / flagship coding), or any OpenAI-compatible endpoint (OpenRouter, vLLM, Together).<br>• **Hybrid Mode:** Mix Local Fast (contextualization/grading) + Cloud Coding (complex React/Next.js or multi-file refactors).<br>• **Server-Side Keys Only:** Keys stay strictly in backend `.env` (`pydantic-settings`); browser never sees raw secrets.<br>• **Privacy & Budget Guards:** Presidio scrubs PII before cloud egress; `restricted` clearance runs block cloud providers (auto-fallback to Ollama unless explicitly overridden); per-wave USD cost & optional run budget cap enforced. | Delivers zero-key local reproducibility for demos and restricted repos while unlocking frontier reasoning for complex real-world and HTML/CSS/JS → React/Next.js modernizations. |
| **Local-Pinned 768d Embeddings** (`nomic-embed-text` via Ollama / local FastEmbed fallback) | Always generates `768d` vectors locally regardless of which chat LLM provider (Ollama, Claude, OpenAI) is selected for a run. | Prevents PostgreSQL `pgvector` schema/dimension breaks or expensive KB re-indexing whenever users switch chat models in the UI. |
| **Provider-Native CAG (Prompt / KV-Cache Prefix Reuse)** | Pins immutable target-version style guides (Pydantic V2, SQLAlchemy 2.0, React 19, Next.js App Router, Tailwind v4), forbidden legacy/DOM patterns, `AGENTS.md` repo map, and static tool schemas using provider-native caching (**Ollama** `keep_alive="15m"` KV prefix, **Anthropic** `cache_control: ephemeral`, **OpenAI** automatic prefix cache). | Across 30–80+ multi-wave turns, append-only prefix stability slashes latency and cloud token costs while keeping output style uniform across waves. |
| **Production Hybrid RAG** (**IBM Docling** + **Contextual Retrieval** + **PostgreSQL 17 `pgvector`/`pgvectorscale` + FTS** + **RRF** + **FastEmbed ONNX Reranker**) | Parses official Python & Web migration guide PDFs/Markdown, dense **Old API → New API breaking-change tables**, and user-uploaded Custom Migration docs via Docling, enriches chunks contextually, searches via hybrid FTS + local 768d vectors + RRF, and reranks top-30 locally via **FastEmbed** under **hierarchical RLS**. | Exact renamed APIs (`@root_validator`, `Query.get()`, `router.push`) need BM25; behavioral and framework architecture caveats (Next.js hydration, App Router layouts) need dense search + Docling table preservation. |
| **Bi-Temporal Polyglot GraphRAG** (**Rust `tree-sitter` + `ast-grep` + `git2`** → **FalkorDB**) | Bi-temporal dependency & wave-state graph spanning Python (`Module`, `Symbol`, `DeprecatedAPI`) and Web (`Page`, `Stylesheet`, `Script`, `DOMBinding`, `Component`, `Route`), plus `MigrationWave` and `Commit (valid_from, valid_to)`. | Computes exact leaf-first waves (Track A) and scaffold → logic → components → routes waves (Track B) while tracking live upstream migration state. |
| **Agentic RAG** (CRAG Mapping Grader + Isolated LangChain Subagents) | Orchestrates per-wave Guide/Architecture RAG and Caller/DOM-Impact Graph subagents, grades mapping completeness (`SUFFICIENT` / `AMBIGUOUS`), and triggers targeted follow-up retrieval before editing files. | Prevents blind codemod and broken component-boundary mistakes on nuanced API or framework shifts. |

---

## 3. Open Agent Standards & Protocols (Full 2026 Quad)

| Standard | Layer | Exact Usage in MigrateForge |
| :--- | :--- | :--- |
| **MCP (Model Context Protocol — Streamable HTTP)** | Agent ↔ Tools & Data | Connects LangChain subagents to unified **`migrate-repo-mcp` (Rust)** and **`knowledge-mcp` (Python)** with out-of-band tenant/clearance/run HTTP headers. |
| **A2A (Agent2Agent Protocol)** | Agent ↔ External Agents | FastAPI publishes `/.well-known/agent-card.json` and A2A task lifecycle routes so external platform orchestrators can trigger Python or Web wave migrations programmatically. |
| **AG-UI (Agent-User Interaction Protocol)** | Agent ↔ Frontend UI | FastAPI native SSE streams standardized AG-UI events (`RUN_*`, `STEP_*`, `TOOL_CALL_*`, `STATE_DELTA`, plus custom Wave DAG, diff, USD cost, and Legacy-vs-Migrated screenshot payloads) straight to `assistant-ui`. |
| **OpenTelemetry GenAI Semantic Conventions** | Agent ↔ Observability | Vendor-neutral spans linking FastAPI, LangGraph waves, multi-provider LLM calls (with token/USD/cache attributes), Rust `migrate-repo-mcp`, and sandboxes into **Langfuse v4**. |
| **`AGENTS.md` & Agent Skills (`SKILL.md` — Linux Foundation AAIF)** | Repo Legibility & Progressive Disclosure | Lean `AGENTS.md` map pinned in CAG prefix + modular `skills/migrate-*.md` playbooks (`migrate-pydantic-v2`, `migrate-sqlalchemy-20`, `migrate-fastapi-lifespan`, `migrate-html-to-react`, `migrate-html-to-nextjs`, `migrate-jquery-to-react`) loaded on demand per blueprint. |

---

## 4. Polyglot Rust AST, Wave-DAG & CLI (`rust/`)

| Crate / Tool | Role in MigrateForge | Why Rust Here |
| :--- | :--- | :--- |
| **`rmcp`** + **`axum`** + **`tokio`** | Runs unified **`migrate-repo-mcp`** over MCP Streamable HTTP as a ~15–20 MB static binary. | Fast, clean polyglot MCP service boundary with zero runtime overhead. |
| **`tree-sitter`** (`python`, `html`, `css`, `javascript`, `typescript`/TSX) + **`ast-grep-core`** | Scans legacy Python constructs (`class Config`, `@validator`, `session.query()`, `@app.on_event`, `datetime.utcnow`) **and** Web/DOM/JS patterns (`<script src>`, `<link href>`, DOM `#id`/`.class` selectors, `document.getElementById`, `innerHTML`, inline `onclick=`, `$.ajax`, `var`), proving **0 target AST violations remain** after each wave. | Regex codemods corrupt markup/strings and miss nested JSX/AST constructs; native Rust grammars parse all 6 languages in milliseconds. |
| **`ignore`** + **`grep-searcher`** | Parallel `ripgrep`-engine cross-repo symbol, CSS class, and DOM selector reference lookup across callers, markup, and tests. | Sub-millisecond reference discovery for impact analysis across Python and Web repos. |
| **Tarjan SCC + Kahn Topological Planner** | Condenses cyclic imports/references into Strongly Connected Components before Kahn sorting into cycle-safe waves (Track A) and builds dependency-ordered Scaffold → Logic/State → Components → Routes → Optional Cutover plans (Track B). | Deterministic, cycle-safe wave ordering even in messy real-world legacy repos. |
| **`git2`** | Handles local repo attachment, isolated local cloning of remote Git URLs (never auto-pushing), per-wave branch/diff management, optional Cutover commits, wave file-scope enforcement, and anti-suppression checking (`# type: ignore`, `# noqa`, `@ts-ignore`, `@ts-expect-error`, `eslint-disable`). | Guarantees each wave touches only its scoped files and blocks analyzer-silencing cheats across both Python and JS/TS. |
| **`clap`** + **`serde`** + **`tracing`** + **`metrics`** + **`tower`** | Powers **`migrateforge` CLI** (`migrateforge plan`, `run-wave`, `eval`, `status`, `--provider`, `--target-framework`), strict JSON schemas, OTel logs, Prometheus `/metrics`, and HTTP resilience. | Fast terminal-first platform-engineering DX mirroring the UI Wizard. |

---

## 5. Context Engineering & Two-Stage Polyglot Sandbox Harness

| Technique / Component | Implementation in MigrateForge | Failure Mode Prevented |
| :--- | :--- | :--- |
| **Per-Wave Fresh Context + Provider-Native CAG** | Each wave starts in a **fresh working context** seeded with the immutable CAG prefix + compact summary of completed waves, leveraging Ollama KV-cache, Anthropic `cache_control`, or OpenAI prefix cache. | Prevents 80-turn multi-module / multi-page migrations from suffering Context Rot while minimizing TTFT and token cost. |
| **Sub-Agent Isolation & Disk Offloading** | Guide/Architecture RAG and Caller/DOM-Impact explorers run in ephemeral contexts; tool outputs >4 KB spill to `/workspace/artifacts/<run_id>/...`; stale turns prune past 60% working budget. | Keeps both local 16K–32K Ollama windows and cloud context budgets focused strictly on the active wave. |
| **Two-Stage Polyglot Docker Sandboxes (`docker-py` + pluggable `SandboxRunner`)** | Two pre-baked offline images: **`migrateforge-sandbox:py312`** (`uv` wheelhouse, `pytest`, `ruff`, `ty`) and **`migrateforge-sandbox:node22-pw`** (Node 22, offline `pnpm` store with React/Vite/Next.js/Tailwind/Zustand, `tsc`, ESLint/Biome, Chromium + Playwright).<br>• **Stage 1 (Pre-Flight Hydrate):** Deterministically hydrates lockfile/preset dependencies *before* agent execution.<br>• **Stage 2 (Locked Verification):** Runs all LLM-edited code strictly under `--network=none`, `--read-only`, non-root UID, 2 CPU / 2–4 GB RAM / 256 PIDs, 60s cmd / 5m wave caps. | Supports arbitrary user repos (local paths or Git URLs) with extra packages while preserving strict `OWASP ASI05` zero-network execution during agent code runs. |
| **Track A & Track B Mechanical Backpressure** | **Track A (Python In-Place):** Red baseline → Green (`ast-grep == 0` + `pytest` + `ruff` + strict `ty`).<br>**Track B (Frontend Side-by-Side 3-Layer Gate):**<br>1. *Hard Gate 1:* `tsc --noEmit` + ESLint/Biome + `vite`/`next build` + Rust `ast-grep` anti-pattern/anti-cheat check.<br>2. *Hard Gate 2:* Playwright behavioral E2E parity + zero console/hydration errors against legacy & migrated builds.<br>3. *Advisory Gate 3:* Desktop + mobile Legacy vs. Migrated screenshots + soft visual-diff metric surfaced in HITL UI.<br>**Custom Mode:** Runs configured build + test + lint checks (plus optional user-supplied `ast-grep` rules). | Eliminates half-migrated files, broken builds, hydration bugs, and silent functional regressions. |
| **Anti-Cheat, Loop & Budget Middleware** | `LoopDetectionMiddleware` (max 4 attempts/wave), `BudgetGuardMiddleware` (enforces `max_run_budget_usd`), `PreCompletionChecklistMiddleware`, and Rust `verify_wave_diff` blocking test deletions, out-of-scope edits, `# type: ignore`/`# noqa`/`@ts-ignore`/`eslint-disable` suppressions, and raw DOM leaks (`ASI02`/`ASI10`). | Prevents any LLM (local or cloud) from cheating verification or burning runaway API spend. |

---

## 6. Databases, Caching & Migrations

| Technology | Role in MigrateForge | Purpose |
| :--- | :--- | :--- |
| **PostgreSQL 17** (`pgvector` + `pgvectorscale` + FTS `TSVECTOR`/GIN + **RLS**) | Unified **local-pinned 768d** vector + lexical migration guide KB (official + custom uploaded docs), migration blueprints & run records, per-wave USD cost ledger, LangGraph `PostgresSaver` wave checkpoints, team style preference `Store`, and hierarchical RLS. | Single consolidated local database with hybrid search, durable checkpoints, cost auditability, and tenant RLS. |
| **SQLAlchemy 2.0 (async) + `psycopg` v3 + Alembic** | Typed async DB access and versioned forward/rollback migrations. | Production Python data-layer hygiene. |
| **FalkorDB** | Lightweight (~50 MB) openCypher graph database for bi-temporal Python & Web dependencies and wave-completion state. | Instant dependency traversal and live upstream-migrated status tracking across both tracks. |
| **Redis** | Tenant-and-clearance-keyed semantic cache + async ingestion queue for Docling PDF/doc parsing. | Zero cross-tenant cache bleed and non-blocking guide ingestion. |
| **ClickHouse** | Bundled analytical store powering self-hosted **Langfuse v4**. | Fast per-wave trace, cost, and multi-provider eval analytics. |

---

## 7. Backend API, Migration War-Room UI & Security

| Technology | Role in MigrateForge | Purpose |
| :--- | :--- | :--- |
| **FastAPI** (native `EventSourceResponse` SSE) + **`pydantic-settings`** + **`tenacity`** | Async SSE/AG-UI/A2A API, server-side provider key management & `/api/providers` availability endpoint (exposes capabilities/models only, never keys), custom doc upload endpoint, `/healthz`/`/readyz`, retries, and **`Idempotency-Key`** enforcement on wave approvals. | Clean, fail-fast backend preventing duplicate wave commits and keeping cloud keys off the browser. |
| **Next.js (App Router) + React 19 + TypeScript + Tailwind CSS v4 + `shadcn/ui`** | **Migration War-Room Studio** built on copy-paste `shadcn/ui` primitives: includes the **Selectable Migration Configurator Wizard** (Target Source, Track/Preset/Custom Mode, Framework/Language/Styling/State/Cutover toggles) and **Per-Run Hybrid Provider Selector**. | Linear/Vercel-grade platform workspace where engineers customize every migration visually. |
| **`assistant-ui` (`@assistant-ui/react-ag-ui`) + Vercel AI Elements** | Native **AG-UI** streaming timelines, collapsible breaking-change citations, file trees, tool/cost status badges, and per-wave HITL **Approve Wave PR / Revise Wave / Rollback** cards. | Production agentic UI matching Tailwind v4 tokens without custom SSE reducers. |
| **`react-resizable-panels` + React Flow (`@xyflow/react`) + `Shiki` / Diff Viewer (`@pierre/diffs`) + Screenshot Comparator** | Draggable split panes, interactive color-coded **Topological Wave DAG** (pending / migrating / green / awaiting HITL), GitHub-style split old→new code diffs, and **Legacy-vs-Migrated Desktop/Mobile Screenshot Side-by-Side Viewer** (with advisory visual-diff badge) for Frontend Modernization waves. | Lets engineers review code diffs and live rendered visual fidelity in one unified HITL wave gate. |
| **`@tanstack/react-table` + `Recharts` (`shadcn/ui` Charts) + TanStack Query + Zustand** | Sortable deprecation/DOM-hit tables, monochrome wave burndown, `pass^k`, and **USD cost-per-wave** charts, API caching, and cross-pane sync (clicking a wave node opens its files, diffs, and screenshots). | Cohesive multi-pane review ergonomics. |
| **`Motion` + `cmdk` + `sonner` + `lucide-react` + `next-themes` + Zod v4 + `openapi-typescript`** | Restrained spring transitions, `⌘K` palette, toasts, icons, dark/light theme, AG-UI runtime validation, and CI-checked OpenAPI 3.1 TypeScript contracts. | Polished DX with zero Python ↔ TypeScript DTO drift. |
| **Multi-Store RLS + Microsoft Presidio + Cloud Data-Residency Guard + Prompt-Injection Sanitizer** | Out-of-band signed Demo Persona headers (`tenant_id` + `public < internal < restricted`), Presidio PII scrubbing before *every* cloud LLM call, automatic `restricted` clearance cloud block (fallback to Ollama unless explicitly overridden), `<untrusted_data>` XML framing, and **approve-only** KB/Graph writes (`OWASP ASI01–ASI10`, tested in Scenario 07). | Protects restricted internal guides, prevents PII egress to cloud APIs, and blocks indirect prompt injections hidden in legacy code/HTML comments. |

---

## 8. Observability, Eval-Driven Development, Testing & Daily DX

| Technology | Role in MigrateForge | Purpose |
| :--- | :--- | :--- |
| **Langfuse v4** + **`structlog` / Rust `tracing`** + **Prometheus `/metrics`** | OTel GenAI per-wave trace trees, provider cache-hit & **USD cost** dashboards, correlated JSON logs, and lightweight `/metrics` endpoints. | Separates LLM trace/cost analytics from service SRE telemetry without Grafana bloat. |
| **DeepEval + Ragas + Multi-Provider `pass@3`/`pass^3` Runner + `RecordedChatModel` Cassettes** | Benchmarks all **10 scenarios** (7 Python/Security + 3 Web Modernization) across **Ollama, Claude, and OpenAI**: grades Hybrid+Rerank MRR@5 lift (≥ +15%), Zero-AST-Violation (**100%**), Behavioral Parity (**100%**), `pass@3`/`pass^3`, cost-per-wave, and Scenario 07 Security (**100%**); replay cassettes power fork-safe PR CI. | Quantifies real accuracy vs. cost across local SLMs and cloud frontier models on both migration tracks. |
| **Astral Toolchain (`uv` + `ruff` + `ty`) + Node/Playwright + Test Pyramid** | **`pytest` + `httpx` + `Testcontainers`**, **`cargo test`/`clippy`/`fmt`**, **`vitest`**, and **Playwright** E2E tests (both for War-Room UI smoke and Track B sandbox behavioral/screenshot parity). | Full polyglot verification on every PR. |
| **`just` (`justfile`) + `lefthook` + `gitleaks` + Docker Compose + GitHub Actions CI + ADRs** | One-word daily commands (`just up`, `just test`, `just eval`), pre-commit lint/secret hooks, multi-stage Dockerfiles (`backend`, `rust`, `frontend`, `sandbox-py312`, `sandbox-node22-pw`), fork-safe PR CI, and Architecture Decision Records. | Staff-level daily developer workflow. |

---

## 9. Intentionally Deferred from v1 (Pluggable Interfaces Kept)

- No competing orchestrators (no CrewAI, LlamaIndex, PydanticAI, or Microsoft Agent Framework alongside LangChain v1 + LangGraph v1).
- No extra clusters (no Qdrant, Neo4j, OpenFGA, Kafka, Temporal, Grafana, or Kubernetes in v1—clean adapters preserved).
- No cross-language backend rewrites (e.g., Java → Go or Python → Rust) or live production database DDL migrations in v1.
- No browser-side BYOK cloud key storage or automatic remote `git push` (keys remain server-side `.env`; remote pushes remain manual user actions).
