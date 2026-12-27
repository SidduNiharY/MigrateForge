# ADR-001: Multi-Provider LLM Routing, Local-Pinned Embeddings & Privacy Guard

- **Status:** Accepted
- **Date:** 2026-12-27

## Context
MigrateForge must run zero-key locally for reproducible demos and security-restricted repositories, while also scaling to frontier cloud models (Anthropic Claude, OpenAI) and OpenAI-compatible open-weight endpoints (OpenRouter, vLLM, Together) for complex multi-file Python and React/Next.js migrations.

## Decision
1. **Per-Run Hybrid Two-Tier Routing:** A unified `llm_router` factory exposes Fast and Coding model tiers across `ollama`, `anthropic`, `openai`, and `openai_compatible`. Users select providers per run in the UI/CLI; all API keys reside strictly in server-side `.env` via `pydantic-settings` and are never returned to the browser.
2. **Local-Pinned 768d Embeddings:** Document and query embeddings always use local `nomic-embed-text` (`768d`) regardless of the selected chat LLM, ensuring provider switches never invalidate PostgreSQL `pgvector` indexes.
3. **Provider-Native CAG:** Immutable target-style prefixes use Ollama `keep_alive` KV caching, Anthropic `cache_control: ephemeral`, and OpenAI automatic prefix caching.
4. **Defense-in-Depth Privacy & Cost Guards:**
   - Microsoft Presidio scrubs PII prior to every outbound cloud LLM call.
   - `restricted` clearance runs automatically block cloud providers and fall back to local Ollama unless an explicit authorized override is confirmed.
   - Every LLM call logs tokens and USD cost; `BudgetGuardMiddleware` halts waves before exceeding `max_run_budget_usd`.

## Consequences
- Zero vendor lock-in and full local reproducibility.
- Predictable cost tracking across providers in Langfuse v4 and PostgreSQL.
- Slight latency overhead for Presidio scrubbing on cloud calls, offset by CAG prefix caching.
