"""phase 3 memory ownership and pgvector embeddings

Revision ID: 0003_phase3_memory
Revises: 0002_workspace_pgvector
Create Date: 2026-06-17 18:00:00.000000
"""

from __future__ import annotations

import json

from alembic import op
import sqlalchemy as sa


revision = "0003_phase3_memory"
down_revision = "0002_workspace_pgvector"
branch_labels = None
depends_on = None


def _add_memory_columns() -> None:
    op.add_column(
        "memory_items",
        sa.Column("owner_user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
    )
    op.add_column(
        "memory_items",
        sa.Column("visibility", sa.String(length=32), nullable=False, server_default="private"),
    )
    op.add_column(
        "memory_items",
        sa.Column("source_kind", sa.String(length=100), nullable=True),
    )
    op.add_column(
        "memory_items",
        sa.Column("confidence_score", sa.Float(), nullable=False, server_default="1.0"),
    )
    op.add_column("memory_items", sa.Column("pinned_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("memory_items", sa.Column("corrected_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("memory_items", sa.Column("forgotten_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("memory_items", sa.Column("source_excerpt", sa.Text(), nullable=True))
    op.create_index(
        "ix_memory_items_organization_id_owner_user_id",
        "memory_items",
        ["organization_id", "owner_user_id"],
    )
    op.create_index(
        "ix_memory_items_organization_id_forgotten_at",
        "memory_items",
        ["organization_id", "forgotten_at"],
    )


def _drop_memory_columns() -> None:
    op.drop_index("ix_memory_items_organization_id_forgotten_at", table_name="memory_items")
    op.drop_index("ix_memory_items_organization_id_owner_user_id", table_name="memory_items")
    op.drop_column("memory_items", "source_excerpt")
    op.drop_column("memory_items", "forgotten_at")
    op.drop_column("memory_items", "corrected_at")
    op.drop_column("memory_items", "pinned_at")
    op.drop_column("memory_items", "confidence_score")
    op.drop_column("memory_items", "source_kind")
    op.drop_column("memory_items", "visibility")
    op.drop_column("memory_items", "owner_user_id")


def upgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name

    if dialect == "sqlite":
        with op.batch_alter_table("memory_items") as batch_op:
            batch_op.add_column(sa.Column("owner_user_id", sa.Uuid(as_uuid=True), nullable=True))
            batch_op.add_column(sa.Column("visibility", sa.String(length=32), nullable=False, server_default="private"))
            batch_op.add_column(sa.Column("source_kind", sa.String(length=100), nullable=True))
            batch_op.add_column(sa.Column("confidence_score", sa.Float(), nullable=False, server_default="1.0"))
            batch_op.add_column(sa.Column("pinned_at", sa.DateTime(timezone=True), nullable=True))
            batch_op.add_column(sa.Column("corrected_at", sa.DateTime(timezone=True), nullable=True))
            batch_op.add_column(sa.Column("forgotten_at", sa.DateTime(timezone=True), nullable=True))
            batch_op.add_column(sa.Column("source_excerpt", sa.Text(), nullable=True))
            batch_op.create_index("ix_memory_items_organization_id_owner_user_id", ["organization_id", "owner_user_id"])
            batch_op.create_index("ix_memory_items_organization_id_forgotten_at", ["organization_id", "forgotten_at"])
    else:
        _add_memory_columns()

    if dialect == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")
        op.execute("ALTER TABLE memory_items ADD COLUMN embedding vector(384)")

        rows = bind.execute(
            sa.text(
                "SELECT id, embedding_vector FROM memory_items WHERE embedding_vector IS NOT NULL"
            )
        ).fetchall()
        for row in rows:
            vector = row.embedding_vector
            if isinstance(vector, str):
                vector = json.loads(vector)
            if not isinstance(vector, list) or not vector:
                continue
            vector_literal = "[" + ",".join(str(float(value)) for value in vector) + "]"
            bind.execute(
                sa.text("UPDATE memory_items SET embedding = CAST(:embedding AS vector) WHERE id = :id"),
                {"embedding": vector_literal, "id": row.id},
            )

        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_memory_items_embedding_hnsw "
            "ON memory_items USING hnsw (embedding vector_cosine_ops)"
        )


def downgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name

    if dialect == "postgresql":
        op.execute("DROP INDEX IF EXISTS ix_memory_items_embedding_hnsw")
        op.drop_column("memory_items", "embedding")

    if dialect == "sqlite":
        with op.batch_alter_table("memory_items") as batch_op:
            batch_op.drop_index("ix_memory_items_organization_id_forgotten_at")
            batch_op.drop_index("ix_memory_items_organization_id_owner_user_id")
            batch_op.drop_column("source_excerpt")
            batch_op.drop_column("forgotten_at")
            batch_op.drop_column("corrected_at")
            batch_op.drop_column("pinned_at")
            batch_op.drop_column("confidence_score")
            batch_op.drop_column("source_kind")
            batch_op.drop_column("visibility")
            batch_op.drop_column("owner_user_id")
    else:
        _drop_memory_columns()
