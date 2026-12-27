"""Hybrid RAG store (FTS + Local-Pinned 768d Cosine + RRF + FastEmbed Reranker)
with strict hierarchical Row-Level Security (public < internal < restricted).
"""

from __future__ import annotations

import importlib
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.core.config import Settings
from app.core.llm_router import LocalPinnedEmbeddings
from app.core.security import ClearanceLevel, PersonaContext, clearance_rank
from app.retrieval.docling_etl import DoclingMigrationETL, ParsedChunk

RRF_K = 60


@dataclass(slots=True)
class RetrievalHit:
    """Single ranked migration guide chunk returned by HybridRAGStore."""

    chunk_id: str
    doc_id: str
    title: str
    section_heading: str
    clearance: str
    track: str
    framework: str
    content: str
    contextual_prefix: str
    score: float
    vector_score: float
    lexical_score: float
    rerank_score: float
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class _IndexedChunk:
    chunk: ParsedChunk
    embedding: list[float]
    tokens: list[str]
    token_freq: dict[str, int]


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-zA-Z0-9_@$.-]+", text.lower())


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    return float(dot)


class LocalReranker:
    """FastEmbed ONNX cross-encoder reranker with deterministic lexical+cosine fallback in CI."""

    def __init__(self, *, prefer_fastembed: bool = False) -> None:
        self._reranker: Any | None = None
        self._engine = "hybrid_lexical_fallback"
        if prefer_fastembed:
            try:
                fe_mod = importlib.import_module("fastembed.rerank.cross_encoder")
                self._reranker = fe_mod.TextCrossEncoder(model_name="BAAI/bge-reranker-base")
                self._engine = "fastembed_onnx"
            except Exception:
                self._reranker = None
                self._engine = "hybrid_lexical_fallback"

    @property
    def engine(self) -> str:
        return self._engine

    def score(self, query: str, documents: list[str]) -> list[float]:
        if not documents:
            return []
        if self._reranker is not None:
            try:
                return [float(s) for s in self._reranker.rerank(query, documents)]
            except Exception:
                pass

        # Deterministic exact-symbol + phrase + token coverage reranker
        q_tokens = _tokenize(query)
        q_set = set(q_tokens)
        q_bigrams = {f"{a} {b}" for a, b in zip(q_tokens, q_tokens[1:], strict=False)}
        scores: list[float] = []
        for doc in documents:
            doc_lower = doc.lower()
            doc_tokens = set(_tokenize(doc_lower))
            if not q_set:
                scores.append(0.0)
                continue
            overlap = len(q_set & doc_tokens) / len(q_set)
            bigram_hits = sum(1 for bg in q_bigrams if bg in doc_lower)
            bigram_score = (bigram_hits / len(q_bigrams)) if q_bigrams else 0.0
            # Exact code-symbol boost (e.g. @validator, ConfigDict, innerHTML, session.query)
            code_terms = [t for t in q_set if any(ch in t for ch in ("_", "@", ".", "$"))]
            code_boost = (
                sum(1.0 for t in code_terms if t in doc_lower) / len(code_terms)
                if code_terms
                else 0.0
            )
            scores.append(round(0.50 * overlap + 0.30 * bigram_score + 0.20 * code_boost, 6))
        return scores


class HybridRAGStore:
    """Hybrid FTS + 768d Cosine + RRF + Reranker store enforcing hierarchical RLS."""

    def __init__(
        self,
        settings: Settings,
        *,
        embeddings: LocalPinnedEmbeddings | None = None,
        etl: DoclingMigrationETL | None = None,
        reranker: LocalReranker | None = None,
    ) -> None:
        self._settings = settings
        self._embeddings = embeddings or LocalPinnedEmbeddings(settings)
        self._etl = etl or DoclingMigrationETL(prefer_docling=False)
        self._reranker = reranker or LocalReranker(prefer_fastembed=False)
        self._index: dict[str, _IndexedChunk] = {}

    @property
    def chunk_count(self) -> int:
        return len(self._index)

    @property
    def embeddings(self) -> LocalPinnedEmbeddings:
        return self._embeddings

    def add_chunks(self, chunks: list[ParsedChunk]) -> int:
        """Embed (768d) and index chunks into the hybrid store."""
        for chunk in chunks:
            enriched = chunk.enriched_text
            vec = self._embeddings.embed_text(enriched)
            assert len(vec) == LocalPinnedEmbeddings.DIMENSIONS
            tokens = _tokenize(enriched)
            freq: dict[str, int] = {}
            for tok in tokens:
                freq[tok] = freq.get(tok, 0) + 1
            self._index[chunk.chunk_id] = _IndexedChunk(
                chunk=chunk,
                embedding=vec,
                tokens=tokens,
                token_freq=freq,
            )
        return len(chunks)

    def seed_from_directory(self, directory: Path, *, tenant_id: str = "global") -> int:
        """Ingest all migration guides from disk (e.g. demo_env/knowledge_base/)."""
        chunks = self._etl.ingest_directory(directory, tenant_id=tenant_id)
        return self.add_chunks(chunks)

    def ingest_custom_doc(
        self,
        *,
        doc_id: str,
        title: str,
        content: str,
        tenant_id: str,
        clearance: ClearanceLevel | str,
        track: str = "custom",
        framework: str = "custom",
    ) -> int:
        """Ingest a user-uploaded custom migration document with tenant/clearance RLS tags."""
        chunks = self._etl.parse_markdown_document(
            doc_id=doc_id,
            title=title,
            raw_markdown=content,
            source_path=f"uploaded://{doc_id}.md",
            tenant_id=tenant_id,
            clearance=clearance,
            track=track,
            framework=framework,
        )
        return self.add_chunks(chunks)

    def _rls_allows(self, chunk: ParsedChunk, persona: PersonaContext) -> bool:
        """Hierarchical RLS predicate: tenant match (or global) AND clearance <= persona."""
        tenant_ok = chunk.tenant_id in (persona.tenant_id, "global")
        clearance_ok = clearance_rank(chunk.clearance) <= clearance_rank(persona.clearance)
        return tenant_ok and clearance_ok

    def _bm25_scores(
        self,
        query_tokens: list[str],
        candidates: list[_IndexedChunk],
    ) -> dict[str, float]:
        if not candidates or not query_tokens:
            return {c.chunk.chunk_id: 0.0 for c in candidates}

        n_docs = len(candidates)
        avg_dl = sum(len(c.tokens) for c in candidates) / max(1, n_docs)
        df: dict[str, int] = {}
        unique_q = set(query_tokens)
        for q in unique_q:
            df[q] = sum(1 for c in candidates if q in c.token_freq)

        k1, b = 1.5, 0.75
        scores: dict[str, float] = {}
        for c in candidates:
            dl = len(c.tokens)
            score = 0.0
            for q in unique_q:
                tf = c.token_freq.get(q, 0)
                if tf == 0:
                    continue
                idf = math.log(1.0 + (n_docs - df[q] + 0.5) / (df[q] + 0.5))
                denom = tf + k1 * (1.0 - b + b * (dl / max(1.0, avg_dl)))
                score += idf * ((tf * (k1 + 1.0)) / max(1e-9, denom))
            scores[c.chunk.chunk_id] = score
        return scores

    def search(
        self,
        *,
        query: str,
        persona: PersonaContext,
        top_k: int = 5,
        track: str | None = None,
        framework: str | None = None,
        doc_ids: list[str] | None = None,
        use_hybrid_rerank: bool = True,
    ) -> list[RetrievalHit]:
        """Run RLS-enforced hybrid FTS + 768d cosine + RRF + local reranker search."""
        candidates = [
            item
            for item in self._index.values()
            if self._rls_allows(item.chunk, persona)
            and (track is None or item.chunk.track in (track, "custom"))
            and (framework is None or item.chunk.framework in (framework, "custom", "internal_sdk"))
            and (not doc_ids or item.chunk.doc_id in doc_ids)
        ]
        if not candidates:
            return []

        query_vec = self._embeddings.embed_text(query)
        vec_scores = {
            c.chunk.chunk_id: _cosine_similarity(query_vec, c.embedding) for c in candidates
        }

        if not use_hybrid_rerank:
            ranked_vec = sorted(
                candidates, key=lambda c: vec_scores[c.chunk.chunk_id], reverse=True
            )[:top_k]
            return [
                RetrievalHit(
                    chunk_id=c.chunk.chunk_id,
                    doc_id=c.chunk.doc_id,
                    title=c.chunk.title,
                    section_heading=c.chunk.section_heading,
                    clearance=c.chunk.clearance.value,
                    track=c.chunk.track,
                    framework=c.chunk.framework,
                    content=c.chunk.content,
                    contextual_prefix=c.chunk.contextual_prefix,
                    score=round(vec_scores[c.chunk.chunk_id], 6),
                    vector_score=round(vec_scores[c.chunk.chunk_id], 6),
                    lexical_score=0.0,
                    rerank_score=0.0,
                    metadata=c.chunk.metadata,
                )
                for c in ranked_vec
            ]

        query_tokens = _tokenize(query)
        lex_scores = self._bm25_scores(query_tokens, candidates)

        # Rank lists for RRF
        vec_order = sorted(
            candidates, key=lambda c: vec_scores[c.chunk.chunk_id], reverse=True
        )
        lex_order = sorted(
            candidates, key=lambda c: lex_scores[c.chunk.chunk_id], reverse=True
        )
        vec_rank = {c.chunk.chunk_id: i + 1 for i, c in enumerate(vec_order)}
        lex_rank = {c.chunk.chunk_id: i + 1 for i, c in enumerate(lex_order)}

        rrf_scores: dict[str, float] = {}
        for c in candidates:
            cid = c.chunk.chunk_id
            rrf_scores[cid] = (1.0 / (RRF_K + vec_rank[cid])) + (1.0 / (RRF_K + lex_rank[cid]))

        top_pool = sorted(
            candidates, key=lambda c: rrf_scores[c.chunk.chunk_id], reverse=True
        )[: max(top_k * 4, 20)]

        rerank_raw = self._reranker.score(query, [c.chunk.enriched_text for c in top_pool])
        hits: list[RetrievalHit] = []
        for c, rr_score in zip(top_pool, rerank_raw, strict=False):
            cid = c.chunk.chunk_id
            # Combine normalized RRF + cross-encoder/rerank score
            combined = round(0.45 * (rrf_scores[cid] * 30.0) + 0.55 * rr_score, 6)
            hits.append(
                RetrievalHit(
                    chunk_id=cid,
                    doc_id=c.chunk.doc_id,
                    title=c.chunk.title,
                    section_heading=c.chunk.section_heading,
                    clearance=c.chunk.clearance.value,
                    track=c.chunk.track,
                    framework=c.chunk.framework,
                    content=c.chunk.content,
                    contextual_prefix=c.chunk.contextual_prefix,
                    score=combined,
                    vector_score=round(vec_scores[cid], 6),
                    lexical_score=round(lex_scores[cid], 6),
                    rerank_score=round(rr_score, 6),
                    metadata=c.chunk.metadata,
                )
            )

        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:top_k]
