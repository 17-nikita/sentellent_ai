"""phase 4 multitenancy and background jobs

Revision ID: 0004_phase4_multitenancy
Revises: 0003_phase3_memory
Create Date: 2026-06-18 10:00:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0004_phase4_multitenancy"
down_revision = "0003_phase3_memory"
branch_labels = None
depends_on = None


def _add_organization_email_domain() -> None:
    op.add_column("organizations", sa.Column("email_domain", sa.String(length=255), nullable=True))
    op.create_index("ix_organizations_email_domain", "organizations", ["email_domain"], unique=True)


def _drop_organization_email_domain() -> None:
    op.drop_index("ix_organizations_email_domain", table_name="organizations")
    op.drop_column("organizations", "email_domain")


def _create_background_jobs() -> None:
    op.create_table(
        "background_jobs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_type", sa.String(length=100), nullable=False),
        sa.Column("status", sa.String(length=50), nullable=False, server_default="pending"),
        sa.Column("idempotency_key", sa.String(length=255), nullable=True),
        sa.Column("payload", sa.JSON(), nullable=True),
        sa.Column("result", sa.JSON(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("idempotency_key", name="uq_background_jobs_idempotency_key"),
    )
    op.create_index(
        "ix_background_jobs_organization_id_user_id",
        "background_jobs",
        ["organization_id", "user_id"],
    )
    op.create_index("ix_background_jobs_status", "background_jobs", ["status"])


def _drop_background_jobs() -> None:
    op.drop_index("ix_background_jobs_status", table_name="background_jobs")
    op.drop_index("ix_background_jobs_organization_id_user_id", table_name="background_jobs")
    op.drop_table("background_jobs")


def upgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name

    if dialect == "sqlite":
        with op.batch_alter_table("organizations") as batch_op:
            batch_op.add_column(sa.Column("email_domain", sa.String(length=255), nullable=True))
            batch_op.create_index("ix_organizations_email_domain", ["email_domain"], unique=True)
    else:
        _add_organization_email_domain()

    _create_background_jobs()


def downgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name

    _drop_background_jobs()

    if dialect == "sqlite":
        with op.batch_alter_table("organizations") as batch_op:
            batch_op.drop_index("ix_organizations_email_domain")
            batch_op.drop_column("email_domain")
    else:
        _drop_organization_email_domain()
