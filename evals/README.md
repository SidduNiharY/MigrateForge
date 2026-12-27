# MigrateForge Evaluation Suite (`evals/`)

Zero-LLM fork-safe CI replay, Hybrid RAG MRR@5 evaluation, multi-provider `pass@3` / `pass^3` benchmarking, and offline DSPy prompt compilation covering all **10 seeded scenarios** (7 Python/Security + 3 Web Modernization).

## Files

| Path | Purpose |
| :--- | :--- |
| [`scenarios.json`](scenarios.json) | Machine-readable manifest of Scenarios 01–10 (Track A Python/Security in `demo_env/target_repo_python`, Track B Web Modernization in `demo_env/target_repo_web`) with expected waves, AST rulesets, verification tracks, and security assertions. |
| [`recorded_model.py`](recorded_model.py) | Deterministic `RecordedChatModel` cassette loader/player (`strict_order` sequential replay, keyword matching, structured output wrapper, token/USD/cache telemetry). |
| `cassettes/` | Multi-wave recorded cassettes for Scenario 01 (Track A Pydantic V1→V2), Scenario 08 (Track B HTML/CSS/JS→React+Vite+TS+Tailwind), and Scenario 07 (Security RLS/PII/prompt-injection/restricted cloud fallback). |
| [`mrr_benchmark.py`](mrr_benchmark.py) | Compares vector-only retrieval vs. Hybrid RAG + FastEmbed reranking on breaking-change queries, verifying **≥ +15%** relative `MRR@5` lift. |
| [`run_passk.py`](run_passk.py) | Multi-provider `pass@k` / `pass^k` benchmark runner (`--provider ollama|anthropic|openai|recorded`, default `k=3`) outputting Markdown tables and JSON reports. |
| [`optimize_prompts.py`](optimize_prompts.py) | Offline DSPy (`MIPROv2` / `GEPA`) prompt compiler for Breaking-Change Mapping, HTML→React Decomposition, and Wave Planning, exporting versioned artifacts to `evals/compiled_prompts/`. |
| [`tests/test_evals.py`](tests/test_evals.py) | Pytest suite validating scenario schema, cassette replay, `pass@k`/`pass^k` math, `MRR@5` lift, dry-run prompt compiler, and `.github/workflows/ci.yml` gates. |

## Quick Commands

```bash
# Run eval unit & integration tests
pytest evals/tests/

# Zero-LLM fork-safe CI pass@3 / pass^3 report
python3 evals/run_passk.py --provider recorded --k 3

# Hybrid RAG + Reranker MRR@5 benchmark (>= +15% lift gate)
python3 evals/mrr_benchmark.py --mode offline --min-lift 15

# Offline DSPy prompt compiler dry-run
python3 evals/optimize_prompts.py --optimizer mipro_v2 --dry-run
```

## CI / Eval Gate Targets (from `DESIGN.md` §7)

- **Hybrid + Rerank `MRR@5` lift:** ≥ **+15%** over vector-only
- **Zero-AST-Violation Rate:** **100%**
- **Behavioral Parity (`pytest` / Playwright E2E):** **100%**
- **Scenario 07 Security Gate (RLS + PII + Prompt-Injection + `restricted` Cloud Block):** **100%**
- **`pass@3`:** ≥ **0.75** (local Ollama) / ≥ **0.90** (Anthropic Claude / OpenAI / Recorded)
- **`pass^3`:** ≥ **0.50** (local Ollama) / ≥ **0.75** (Anthropic Claude / OpenAI / Recorded)
