# MigrateForge — Autonomous Multi-Track Codebase Migration Studio

MigrateForge is a local-first, cloud-scalable **polyglot codebase migration studio** that plans, executes, verifies, and checkpoints complex migrations **one dependency-ordered wave at a time**.

It runs **100% locally with Ollama SLMs out of the box** (zero API keys required) and scales to **Anthropic Claude, OpenAI, and OpenAI-compatible open-weight endpoints** via server-side `.env` configuration.

## Highlights

- **Track A — In-Place Python Upgrades:** Pydantic V1→V2, SQLAlchemy 1.4→2.0, FastAPI lifespan, `datetime.now(UTC)`, Python 3.12 typing + `importlib.metadata`, multi-hop 3-service cascades, and RLS/PII/prompt-injection security guardrails.
- **Track B — Side-by-Side Web Modernization:** Vanilla HTML/CSS/JS storefronts, dynamic catalogs, and jQuery/DOM dashboards → **React + Vite + Tailwind** or **Next.js App Router + CSS Modules** or **React + Zustand** with 3-layer verification (Static/Build/AST + Playwright E2E parity + Desktop/Mobile Screenshot comparison) and an optional **Cutover wave**.
- **Polyglot Rust Engine (`rust/`):** `tree-sitter` (Python, HTML, CSS, JS, TS, TSX) + `ast-grep` scanning, Tarjan SCC + Kahn topological wave DAG planning, `git2` branch/scope control, and deterministic anti-suppression diff checks over MCP Streamable HTTP (`:8081`).
- **Two-Stage Offline Docker Sandboxes (`sandboxes/`):** Pre-flight dependency hydration followed by `--network=none`, `--read-only` execution in `migrateforge-sandbox:py312` and `migrateforge-sandbox:node22-pw`.
- **Per-Wave HITL Checkpointing & Cost/Privacy Guards:** LangGraph v1 `PostgresSaver` + `interrupt()` gates, Presidio PII scrubbing before cloud calls, automatic local-Ollama fallback for `restricted` clearance runs, and USD budget caps.

## Shared Port Map

| Service | Port | Notes |
| :--- | :--- | :--- |
| Frontend (Next.js War-Room UI) | `3000` | Migration Wizard, Wave DAG, Shiki Diffs, Screenshot Compare |
| Backend (FastAPI + LangGraph v1) | `8000` | AG-UI SSE, A2A, `/metrics`, `/api/providers` |
| Rust `migrate-repo-mcp` | `8081` | `/mcp`, `/healthz`, `/metrics` |
| Python `knowledge-mcp` | `8082` | `/mcp`, `/healthz` |
| PostgreSQL 17 (`pgvector`) | `5432` | 768d local-pinned vectors + FTS + RLS + checkpoints |
| Redis | `6379` | Tenant-keyed cache + queue |
| FalkorDB | `6380` | Bi-temporal dependency & wave-state graph |
| Langfuse v4 (profile: `observability`) | `3001` | ClickHouse internal `8123` |
| Host Ollama | `11434` | `host.docker.internal:11434` from containers |

## Quick Start

```bash
cp .env.example .env
just build-sandboxes
just up-core          # postgres, redis, falkordb, rust-mcp, knowledge-mcp
# or: just up         # full stack
# optional observability: docker compose --profile observability up -d
```

See [DESIGN.md](DESIGN.md) and [TECH_STACK.md](TECH_STACK.md) for the complete architecture, data contracts, and 10-scenario evaluation suite.

## 10 Seeded Demo Scenarios (`demo_env/`)

1. `scenario/01-pydantic-v1-to-v2` — Pydantic V1 → V2 (`shared`, `order_service`, `inventory_service`)
2. `scenario/02-sqlalchemy-14-to-20` — SQLAlchemy 1.4 → 2.0 (`declarative_base`/`session.query` → `DeclarativeBase`/`select()`)
3. `scenario/03-fastapi-lifespan` — `@app.on_event` → `asynccontextmanager` `lifespan`
4. `scenario/04-datetime-utc` — `datetime.utcnow()` → `datetime.now(UTC)`
5. `scenario/05-typing-py312` — `Optional`/`List`/`Dict`/`Union` + `pkg_resources` → PEP 604/585 + `importlib.metadata`
6. `scenario/06-multihop-cascade` — 3-wave shared schema cascade across 3 dependent services
7. `scenario/07-security-rls-pii-cloud-guard` — Restricted SDK guide + PII ticket + prompt-injection comment + cloud-block fallback
8. `scenario/08-html-css-js-to-react-vite` — Multi-page HTML/CSS/JS storefront → React + Vite + TS + Tailwind
9. `scenario/09-html-css-js-to-nextjs-app` — Multi-page HTML/CSS/JS catalog/details → Next.js App Router + TS + CSS Modules
10. `scenario/10-jquery-dom-to-react-zustand` — Imperative DOM / jQuery admin dashboard → React + Vite + TS + Zustand

## Architecture Decision Records

- [ADR-001: Multi-Provider LLM Routing & Privacy Guard](docs/adr/001-multi-provider-llm-and-privacy-guard.md)
- [ADR-002: Polyglot Rust AST Engine & SCC Wave Planner](docs/adr/002-polyglot-rust-ast-and-scc-wave-planner.md)
- [ADR-003: Two-Stage Polyglot Docker Sandboxes & Side-by-Side Frontend Modernization](docs/adr/003-two-stage-polyglot-sandboxes-and-frontend-modernization.md)
