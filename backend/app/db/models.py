"""SQLAlchemy 2.0 async ORM models for MigrateForge.

Supports PostgreSQL 17 (with 768d pgvector + TSVECTOR + RLS) in production
and seamless SQLite/in-memory fallback in unit tests.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import JSON

# Portable JSON type: JSONB on Postgres, JSON on SQLite
PortableJSON = JSON().with_variant(JSONB(), "postgresql")


def _utc_now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    """Typed SQLAlchemy 2.0 DeclarativeBase."""


class MigrationRun(Base):
    """Top-level migration run state & blueprint persistence."""

    __tablename__ = "migration_runs"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    clearance: Mapped[str] = mapped_column(String(32), nullable=False, default="internal", index=True)
    track: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued", index=True)
    spec_json: Mapped[dict[str, Any]] = mapped_column(PortableJSON, nullable=False)
    effective_providers_json: Mapped[dict[str, Any]] = mapped_column(PortableJSON, nullable=False, default=dict)
    waves_json: Mapped[list[dict[str, Any]]] = mapped_column(PortableJSON, nullable=False, default=list)
    verifications_json: Mapped[list[dict[str, Any]]] = mapped_column(PortableJSON, nullable=False, default=list)
    approved_waves_json: Mapped[list[int]] = mapped_column(PortableJSON, nullable=False, default=list)
    current_wave_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_cost_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    pii_redactions_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    prompt_injections_flagged: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utc_now,
        onupdate=_utc_now,
        nullable=False,
    )


class WaveCheckpointRecord(Base):
    """Per-wave verification & HITL approval checkpoint record."""

    __tablename__ = "wave_checkpoints"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    migration_id: Mapped[str] = mapped_column(
        String(128),
        ForeignKey("migration_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tenant_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    wave_index: Mapped[int] = mapped_column(Integer, nullable=False)
    wave_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    git_diff: Mapped[str] = mapped_column(Text, nullable=False, default="")
    verification_json: Mapped[dict[str, Any]] = mapped_column(PortableJSON, nullable=False, default=dict)
    reviewer_action: Mapped[str | None] = mapped_column(String(32), nullable=True)
    reviewer_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    cost_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False)


class CostLedgerEntry(Base):
    """Auditable per-call USD token & cost ledger."""

    __tablename__ = "cost_ledger_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    migration_id: Mapped[str] = mapped_column(
        String(128),
        ForeignKey("migration_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tenant_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    clearance: Mapped[str] = mapped_column(String(32), nullable=False, default="internal")
    wave_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    tier: Mapped[str] = mapped_column(String(16), nullable=False)
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cached_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    fallback_applied: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False)


class KnowledgeChunk(Base):
    """Docling-parsed migration guide chunk with local-pinned 768d vector & FTS text.

    In PostgreSQL 17, the Alembic migration adds native `embedding_vec vector(768)`
    and `tsv tsvector` columns plus GIN/HNSW indexes and hierarchical RLS policies.
    `embedding_json` stores the same 768d vector portably for SQLite/in-memory testing.
    """

    __tablename__ = "knowledge_chunks"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    doc_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    source_path: Mapped[str] = mapped_column(String(512), nullable=False)
    tenant_id: Mapped[str] = mapped_column(String(128), nullable=False, default="demo-tenant", index=True)
    clearance: Mapped[str] = mapped_column(String(32), nullable=False, default="public", index=True)
    track: Mapped[str] = mapped_column(String(64), nullable=False, default="in_place_upgrade", index=True)
    framework: Mapped[str] = mapped_column(String(64), nullable=False, default="python", index=True)
    section_heading: Mapped[str] = mapped_column(String(256), nullable=False, default="")
    contextual_prefix: Mapped[str] = mapped_column(Text, nullable=False, default="")
    content: Mapped[str] = mapped_column(Text, nullable=False)
    embedding_json: Mapped[list[float]] = mapped_column(PortableJSON, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(PortableJSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False)


class IdempotencyRecord(Base):
    """Persistent Idempotency-Key response cache for mutating wave approvals."""

    __tablename__ = "idempotency_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    endpoint: Mapped[str] = mapped_column(String(256), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(256), nullable=False, index=True)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
    response_json: Mapped[dict[str, Any]] = mapped_column(PortableJSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False)
