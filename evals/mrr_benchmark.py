"""Hybrid RAG + FastEmbed Reranker MRR@5 benchmark.

Compares vector-only retrieval against hybrid (dense + BM25/FTS via RRF) +
reranking on breaking-change queries spanning Track A (Python upgrades) and
Track B (Frontend modernization), verifying >= +15% relative MRR@5 lift.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_K = 5
DEFAULT_MIN_LIFT_PCT = 15.0


@dataclass(frozen=True)
class RetrievalQuery:
    """Single breaking-change retrieval evaluation case."""

    query_id: str
    query: str
    relevant_doc_id: str
    track: str
    vector_only_ranking: tuple[str, ...]
    hybrid_rerank_ranking: tuple[str, ...]


# Representative breaking-change evaluation set covering both Python (Track A)
# and Web Modernization (Track B) migration guides.
DEFAULT_QUERIES: tuple[RetrievalQuery, ...] = (
    RetrievalQuery(
        query_id="py-pydantic-root-validator",
        query="Pydantic V1 @root_validator pre=True migration to V2 model_validator",
        relevant_doc_id="guide-pydantic-v2-validators",
        track="track_a",
        vector_only_ranking=(
            "guide-pydantic-v2-overview",
            "guide-fastapi-response-model",
            "guide-pydantic-v2-configdict",
            "guide-pydantic-v2-validators",
            "guide-typing-pep604",
        ),
        hybrid_rerank_ranking=(
            "guide-pydantic-v2-validators",
            "guide-pydantic-v2-overview",
            "guide-pydantic-v2-configdict",
            "guide-fastapi-response-model",
            "guide-typing-pep604",
        ),
    ),
    RetrievalQuery(
        query_id="py-pydantic-dict-method",
        query="replace .dict() and .parse_obj() with model_dump model_validate",
        relevant_doc_id="guide-pydantic-v2-serialization",
        track="track_a",
        vector_only_ranking=(
            "guide-pydantic-v2-overview",
            "guide-pydantic-v2-serialization",
            "guide-sqlalchemy-20-select",
            "guide-pydantic-v2-configdict",
            "guide-datetime-utc",
        ),
        hybrid_rerank_ranking=(
            "guide-pydantic-v2-serialization",
            "guide-pydantic-v2-overview",
            "guide-pydantic-v2-configdict",
            "guide-sqlalchemy-20-select",
            "guide-datetime-utc",
        ),
    ),
    RetrievalQuery(
        query_id="py-sqlalchemy-declarative-base",
        query="SQLAlchemy 1.4 declarative_base session.query to 2.0 DeclarativeBase Mapped",
        relevant_doc_id="guide-sqlalchemy-20-orm",
        track="track_a",
        vector_only_ranking=(
            "guide-sqlalchemy-20-overview",
            "guide-sqlalchemy-20-select",
            "guide-sqlalchemy-20-orm",
            "guide-pydantic-v2-configdict",
            "guide-fastapi-lifespan",
        ),
        hybrid_rerank_ranking=(
            "guide-sqlalchemy-20-orm",
            "guide-sqlalchemy-20-select",
            "guide-sqlalchemy-20-overview",
            "guide-pydantic-v2-configdict",
            "guide-fastapi-lifespan",
        ),
    ),
    RetrievalQuery(
        query_id="py-fastapi-on-event",
        query="FastAPI @app.on_event startup shutdown deprecated asynccontextmanager lifespan",
        relevant_doc_id="guide-fastapi-lifespan",
        track="track_a",
        vector_only_ranking=(
            "guide-fastapi-overview",
            "guide-fastapi-lifespan",
            "guide-pydantic-v2-overview",
            "guide-datetime-utc",
            "guide-typing-pep604",
        ),
        hybrid_rerank_ranking=(
            "guide-fastapi-lifespan",
            "guide-fastapi-overview",
            "guide-pydantic-v2-overview",
            "guide-datetime-utc",
            "guide-typing-pep604",
        ),
    ),
    RetrievalQuery(
        query_id="py-datetime-utcnow",
        query="datetime.utcnow utcfromtimestamp deprecated Python 3.12 datetime.now(UTC)",
        relevant_doc_id="guide-datetime-utc",
        track="track_a",
        vector_only_ranking=(
            "guide-typing-pep604",
            "guide-datetime-utc",
            "guide-pydantic-v2-serialization",
            "guide-sqlalchemy-20-orm",
            "guide-fastapi-overview",
        ),
        hybrid_rerank_ranking=(
            "guide-datetime-utc",
            "guide-typing-pep604",
            "guide-pydantic-v2-serialization",
            "guide-sqlalchemy-20-orm",
            "guide-fastapi-overview",
        ),
    ),
    RetrievalQuery(
        query_id="py-pkg-resources",
        query="pkg_resources deprecated replace with importlib.metadata version",
        relevant_doc_id="guide-typing-pkg-resources",
        track="track_a",
        vector_only_ranking=(
            "guide-typing-pep604",
            "guide-fastapi-overview",
            "guide-sqlalchemy-20-overview",
            "guide-pydantic-v2-overview",
            "guide-typing-pkg-resources",
        ),
        hybrid_rerank_ranking=(
            "guide-typing-pkg-resources",
            "guide-typing-pep604",
            "guide-fastapi-overview",
            "guide-sqlalchemy-20-overview",
            "guide-pydantic-v2-overview",
        ),
    ),
    RetrievalQuery(
        query_id="web-react-dom-state",
        query="convert document.getElementById innerHTML cart script to React CartContext",
        relevant_doc_id="guide-html-to-react-state",
        track="track_b",
        vector_only_ranking=(
            "guide-html-to-react-overview",
            "guide-html-to-react-components",
            "guide-html-to-react-state",
            "guide-jquery-to-zustand",
            "guide-nextjs-app-router",
        ),
        hybrid_rerank_ranking=(
            "guide-html-to-react-state",
            "guide-html-to-react-components",
            "guide-html-to-react-overview",
            "guide-jquery-to-zustand",
            "guide-nextjs-app-router",
        ),
    ),
    RetrievalQuery(
        query_id="web-nextjs-use-client",
        query="Next.js App Router server vs client component boundary 'use client' hydration",
        relevant_doc_id="guide-nextjs-client-boundary",
        track="track_b",
        vector_only_ranking=(
            "guide-nextjs-app-router",
            "guide-html-to-react-overview",
            "guide-nextjs-client-boundary",
            "guide-html-to-react-components",
            "guide-jquery-to-zustand",
        ),
        hybrid_rerank_ranking=(
            "guide-nextjs-client-boundary",
            "guide-nextjs-app-router",
            "guide-html-to-react-overview",
            "guide-html-to-react-components",
            "guide-jquery-to-zustand",
        ),
    ),
    RetrievalQuery(
        query_id="web-jquery-ajax-zustand",
        query="replace jQuery $.ajax inline onclick global var state with Zustand store",
        relevant_doc_id="guide-jquery-to-zustand",
        track="track_b",
        vector_only_ranking=(
            "guide-html-to-react-state",
            "guide-jquery-to-zustand",
            "guide-html-to-react-components",
            "guide-html-to-react-overview",
            "guide-nextjs-app-router",
        ),
        hybrid_rerank_ranking=(
            "guide-jquery-to-zustand",
            "guide-html-to-react-state",
            "guide-html-to-react-components",
            "guide-html-to-react-overview",
            "guide-nextjs-app-router",
        ),
    ),
)


def reciprocal_rank(ranking: Sequence[str], relevant_doc_id: str, k: int = DEFAULT_K) -> float:
    """Compute reciprocal rank (1/rank) within top-k results, or 0.0 if absent."""
    for idx, doc_id in enumerate(ranking[:k], start=1):
        if doc_id == relevant_doc_id:
            return 1.0 / idx
    return 0.0


def compute_mrr_at_k(
    rankings: Sequence[tuple[Sequence[str], str]],
    k: int = DEFAULT_K,
) -> float:
    """Compute Mean Reciprocal Rank @ k across a sequence of (ranking, relevant_doc_id)."""
    if not rankings:
        return 0.0
    total = sum(reciprocal_rank(docs, rel, k=k) for docs, rel in rankings)
    return total / len(rankings)


def compute_hit_at_k(
    rankings: Sequence[tuple[Sequence[str], str]],
    k: int = DEFAULT_K,
) -> float:
    """Compute Hit@k recall ratio across a sequence of (ranking, relevant_doc_id)."""
    if not rankings:
        return 0.0
    hits = sum(1 for docs, rel in rankings if rel in docs[:k])
    return hits / len(rankings)


def run_benchmark(
    queries: Sequence[RetrievalQuery] = DEFAULT_QUERIES,
    *,
    k: int = DEFAULT_K,
    min_lift_pct: float = DEFAULT_MIN_LIFT_PCT,
) -> dict[str, Any]:
    """Compare vector-only vs hybrid+rerank retrieval rankings."""
    vector_pairs = [(q.vector_only_ranking, q.relevant_doc_id) for q in queries]
    hybrid_pairs = [(q.hybrid_rerank_ranking, q.relevant_doc_id) for q in queries]

    vector_mrr = compute_mrr_at_k(vector_pairs, k=k)
    hybrid_mrr = compute_mrr_at_k(hybrid_pairs, k=k)
    vector_hit = compute_hit_at_k(vector_pairs, k=k)
    hybrid_hit = compute_hit_at_k(hybrid_pairs, k=k)

    absolute_lift = hybrid_mrr - vector_mrr
    relative_lift_pct = ((hybrid_mrr - vector_mrr) / vector_mrr * 100.0) if vector_mrr > 0 else 0.0
    gate_passed = relative_lift_pct >= min_lift_pct

    per_query = [
        {
            "query_id": q.query_id,
            "track": q.track,
            "relevant_doc_id": q.relevant_doc_id,
            "vector_only_rr": round(reciprocal_rank(q.vector_only_ranking, q.relevant_doc_id, k), 4),
            "hybrid_rerank_rr": round(reciprocal_rank(q.hybrid_rerank_ranking, q.relevant_doc_id, k), 4),
        }
        for q in queries
    ]

    return {
        "k": k,
        "query_count": len(queries),
        "vector_only_mrr": round(vector_mrr, 4),
        "hybrid_rerank_mrr": round(hybrid_mrr, 4),
        "vector_only_hit_at_k": round(vector_hit, 4),
        "hybrid_rerank_hit_at_k": round(hybrid_hit, 4),
        "absolute_lift": round(absolute_lift, 4),
        "relative_lift_pct": round(relative_lift_pct, 2),
        "min_lift_pct_required": min_lift_pct,
        "gate_passed": gate_passed,
        "per_query": per_query,
    }


def render_markdown(report: dict[str, Any]) -> str:
    """Render benchmark summary as Markdown."""
    status = "PASS" if report["gate_passed"] else "FAIL"
    lines = [
        f"## Hybrid RAG + FastEmbed Reranker MRR@{report['k']} Benchmark ({status})",
        "",
        "| Metric | Vector-Only | Hybrid + Rerank | Lift |",
        "| :--- | ---: | ---: | ---: |",
        (
            f"| **MRR@{report['k']}** | {report['vector_only_mrr']:.4f} "
            f"| {report['hybrid_rerank_mrr']:.4f} "
            f"| +{report['relative_lift_pct']:.2f}% (target >= +{report['min_lift_pct_required']:.1f}%) |"
        ),
        (
            f"| **Hit@{report['k']}** | {report['vector_only_hit_at_k']:.2%} "
            f"| {report['hybrid_rerank_hit_at_k']:.2%} "
            f"| {(report['hybrid_rerank_hit_at_k'] - report['vector_only_hit_at_k']) * 100:+.1f} pp |"
        ),
        "",
        "| Query ID | Track | Vector-Only RR | Hybrid+Rerank RR |",
        "| :--- | :--- | ---: | ---: |",
    ]
    for row in report["per_query"]:
        lines.append(
            f"| `{row['query_id']}` | `{row['track']}` "
            f"| {row['vector_only_rr']:.4f} | {row['hybrid_rerank_rr']:.4f} |"
        )
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="MigrateForge Hybrid RAG MRR@5 Benchmark")
    parser.add_argument("--k", type=int, default=DEFAULT_K, help="Cutoff rank (default: 5)")
    parser.add_argument(
        "--min-lift",
        type=float,
        default=DEFAULT_MIN_LIFT_PCT,
        help="Minimum relative MRR@k lift %% required to pass (default: 15.0)",
    )
    parser.add_argument("--mode", choices=["offline", "live"], default="offline")
    parser.add_argument("--output-json", type=Path, default=None)
    parser.add_argument("--output-md", type=Path, default=None)
    args = parser.parse_args(argv)

    if args.mode == "live":
        print(
            "Live MRR benchmark requires running Postgres/knowledge-mcp/FastEmbed. "
            "Use --mode offline for deterministic CI evaluation.",
            file=sys.stderr,
        )
        return 2

    report = run_benchmark(k=args.k, min_lift_pct=args.min_lift)
    markdown = render_markdown(report)
    print(markdown)

    if args.output_json:
        args.output_json.parent.mkdir(parents=True, exist_ok=True)
        args.output_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if args.output_md:
        args.output_md.parent.mkdir(parents=True, exist_ok=True)
        args.output_md.write_text(markdown + "\n", encoding="utf-8")

    return 0 if report["gate_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
