"""Namespace lifecycles from the metric namespace_created (ADR 016).

The table starts empty: no batch before data contract 1.2 has the metric, so nothing is filled here.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "namespace_lifecycles",
        sa.Column("dataset_id", sa.Integer(), nullable=False),
        sa.Column("cluster_id", sa.Integer(), nullable=False),
        sa.Column("namespace", sa.String(length=63), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("first_seen", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["cluster_id"],
            ["clusters.id"],
            name=op.f("fk_namespace_lifecycles_cluster_id_clusters"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["datasets.id"],
            name=op.f("fk_namespace_lifecycles_dataset_id_datasets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "dataset_id",
            "cluster_id",
            "namespace",
            "created_at",
            name=op.f("pk_namespace_lifecycles"),
        ),
    )
    op.create_index("ix_namespace_lifecycles_cluster_id", "namespace_lifecycles", ["cluster_id"])


def downgrade() -> None:
    op.drop_index("ix_namespace_lifecycles_cluster_id", table_name="namespace_lifecycles")
    op.drop_table("namespace_lifecycles")
