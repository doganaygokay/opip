"""Create cluster_groups and clusters.

Revision ID: 0001
Revises:
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamps() -> list[sa.Column[object]]:
    return [
        sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)
        for name in ("created_at", "updated_at")
    ]


def upgrade() -> None:
    op.create_table(
        "cluster_groups",
        sa.Column("id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("name", sa.String(63), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cluster_groups")),
        sa.UniqueConstraint("name", name=op.f("uq_cluster_groups_name")),
    )
    op.create_table(
        "clusters",
        sa.Column("id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("cluster_id", sa.String(63), nullable=False),
        sa.Column("display_name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("environment", sa.String(16), nullable=False),
        sa.Column("network_zone", sa.String(63), nullable=True),
        sa.Column("openshift_version", sa.String(32), nullable=True),
        sa.Column("group_id", sa.Integer(), nullable=True),
        sa.Column("enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_clusters")),
        sa.UniqueConstraint("cluster_id", name=op.f("uq_clusters_cluster_id")),
        sa.ForeignKeyConstraint(
            ["group_id"],
            ["cluster_groups.id"],
            name=op.f("fk_clusters_group_id_cluster_groups"),
            ondelete="SET NULL",
        ),
        sa.CheckConstraint(
            "cluster_id ~ '^[a-z0-9]([a-z0-9-]*[a-z0-9])?$'",
            name=op.f("ck_clusters_cluster_id_format"),
        ),
        sa.CheckConstraint(
            "environment IN ('PROD', 'NONPROD', 'DEV', 'TEST', 'UAT')",
            name=op.f("ck_clusters_environment"),
        ),
    )
    op.create_index(op.f("ix_clusters_group_id"), "clusters", ["group_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_clusters_group_id"), table_name="clusters")
    op.drop_table("clusters")
    op.drop_table("cluster_groups")
