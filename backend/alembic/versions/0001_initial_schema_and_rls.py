"""Initial MigrateForge schema with 768d pgvector, FTS TSVECTOR, and PostgreSQL RLS policies.

Revision ID: 0001_initial_schema_and_rls
Revises:
Create Date: 2026-12-27
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001_initial_schema_and_rls"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    is_pg = bind.dialect.name == "postgresql"
    json_type = postgresql.JSONB() if is_pg else sa.JSON()

    if is_pg:
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "migration_runs",
        sa.Column("id", sa.String(128), primary_key=True),
        sa.Column("tenant_id", sa.String(128), nullable=False),
        sa.Column("clearance", sa.String(32), nullable=False, server_default="internal"),
        sa.Column("track", sa.String(64), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="queued"),
        sa.Column("spec_json", json_type, nullable=False),
        sa.Column("effective_providers_json", json_type, nullable=False),
        sa.Column("waves_json", json_type, nullable=False),
        sa.Column("verifications_json", json_type, nullable=False),
        sa.Column("approved_waves_json", json_type, nullable=False),
        sa.Column("current_wave_index", sa.Integer(), nullable=True),
        sa.Column("total_cost_usd", sa.Float(), nullable=False, server_default="0"),
        sa.Column("pii_redactions_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("prompt_injections_flagged", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_migration_runs_tenant_id", "migration_runs", ["tenant_id"])

    op.create_table(
        "wave_checkpoints",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "migration_id",
            sa.String(128),
            sa.ForeignKey("migration_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.String(128), nullable=False),
        sa.Column("wave_index", sa.Integer(), nullable=False),
        sa.Column("wave_kind", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("git_diff", sa.Text(), nullable=False, server_default=""),
        sa.Column("verification_json", json_type, nullable=False),
        sa.Column("reviewer_action", sa.String(32), nullable=True),
        sa.Column("reviewer_notes", sa.Text(), nullable=True),
        sa.Column("cost_usd", sa.Float(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_wave_checkpoints_migration_id", "wave_checkpoints", ["migration_id"])

    op.create_table(
        "cost_ledger_entries",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "migration_id",
            sa.String(128),
            sa.ForeignKey("migration_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.String(128), nullable=False),
        sa.Column("clearance", sa.String(32), nullable=False, server_default="internal"),
        sa.Column("wave_index", sa.Integer(), nullable=True),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("model", sa.String(128), nullable=False),
        sa.Column("tier", sa.String(16), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("output_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cached_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cost_usd", sa.Float(), nullable=False, server_default="0"),
        sa.Column("fallback_applied", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_cost_ledger_migration_id", "cost_ledger_entries", ["migration_id"])

    op.create_table(
        "knowledge_chunks",
        sa.Column("id", sa.String(128), primary_key=True),
        sa.Column("doc_id", sa.String(128), nullable=False),
        sa.Column("title", sa.String(256), nullable=False),
        sa.Column("source_path", sa.String(512), nullable=False),
        sa.Column("tenant_id", sa.String(128), nullable=False, server_default="demo-tenant"),
        sa.Column("clearance", sa.String(32), nullable=False, server_default="public"),
        sa.Column("track", sa.String(64), nullable=False, server_default="in_place_upgrade"),
        sa.Column("framework", sa.String(64), nullable=False, server_default="python"),
        sa.Column("section_heading", sa.String(256), nullable=False, server_default=""),
        sa.Column("contextual_prefix", sa.Text(), nullable=False, server_default=""),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("embedding_json", json_type, nullable=False),
        sa.Column("metadata_json", json_type, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_knowledge_chunks_tenant_clearance", "knowledge_chunks", ["tenant_id", "clearance"])

    op.create_table(
        "idempotency_records",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("tenant_id", sa.String(128), nullable=False),
        sa.Column("endpoint", sa.String(256), nullable=False),
        sa.Column("idempotency_key", sa.String(256), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("response_json", json_type, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_idempotency_lookup", "idempotency_records", ["tenant_id", "endpoint", "idempotency_key"])

    if is_pg:
        # Local-pinned 768d pgvector column + generated FTS TSVECTOR column + indexes
        op.execute("ALTER TABLE knowledge_chunks ADD COLUMN embedding_vec vector(768)")
        op.execute(
            "ALTER TABLE knowledge_chunks ADD COLUMN tsv tsvector "
            "GENERATED ALWAYS AS (to_tsvector('english', coalesce(title,'') || ' ' || coalesce(contextual_prefix,'') || ' ' || content)) STORED"
        )
        op.execute("CREATE INDEX ix_knowledge_chunks_tsv ON knowledge_chunks USING GIN (tsv)")
        op.execute(
            "CREATE INDEX ix_knowledge_chunks_vec ON knowledge_chunks "
            "USING hnsw (embedding_vec vector_cosine_ops)"
        )

        # Hierarchical clearance helper function: public (0) < internal (1) < restricted (2)
        op.execute(
            """
            CREATE OR REPLACE FUNCTION migrateforge_clearance_rank(lvl text) RETURNS integer AS $$
            BEGIN
                RETURN CASE lower(coalesce(lvl, 'public'))
                    WHEN 'public' THEN 0
                    WHEN 'internal' THEN 1
                    WHEN 'restricted' THEN 2
                    ELSE 0
                END;
            END;
            $$ LANGUAGE plpgsql IMMUTABLE;
            """
        )

        # Enable & force PostgreSQL Row-Level Security (RLS)
        for table in ("knowledge_chunks", "migration_runs", "cost_ledger_entries"):
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
            op.execute(
                f"""
                CREATE POLICY {table}_rls_policy ON {table}
                USING (
                    (tenant_id = current_setting('app.tenant_id', true) OR tenant_id = 'global')
                    AND migrateforge_clearance_rank(clearance)
                        <= migrateforge_clearance_rank(current_setting('app.clearance', true))
                )
                """
            )


def downgrade() -> None:
    bind = op.get_bind()
    is_pg = bind.dialect.name == "postgresql"
    if is_pg:
        for table in ("knowledge_chunks", "migration_runs", "cost_ledger_entries"):
            op.execute(f"DROP POLICY IF EXISTS {table}_rls_policy ON {table}")
        op.execute("DROP FUNCTION IF EXISTS migrateforge_clearance_rank(text)")

    op.drop_table("idempotency_records")
    op.drop_table("knowledge_chunks")
    op.drop_table("cost_ledger_entries")
    op.drop_table("wave_checkpoints")
    op.drop_table("migration_runs")
