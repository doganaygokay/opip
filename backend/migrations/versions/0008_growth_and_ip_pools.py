"""Application group mappings and EgressIP pools with versions and snapshots (ADR 015).

Only new tables: nothing stored so far changes.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-22
"""

from collections.abc import Sequence
from datetime import datetime

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _now() -> "sa.Column[datetime]":
    return sa.Column(
        "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def upgrade() -> None:
    op.create_table(
        "app_group_mappings",
        sa.Column("id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("cluster_id", sa.Integer(), nullable=False),
        sa.Column("namespace", sa.String(length=63), nullable=False),
        sa.Column("group_name", sa.String(length=63), nullable=False),
        sa.Column("environment", sa.String(length=16), nullable=False),
        sa.Column("changed_by", sa.String(length=100), nullable=True),
        _now(),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["cluster_id"],
            ["clusters.id"],
            name=op.f("fk_app_group_mappings_cluster_id_clusters"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_app_group_mappings")),
        sa.UniqueConstraint(
            "cluster_id", "namespace", name=op.f("uq_app_group_mappings_cluster_id_namespace")
        ),
    )
    op.create_table(
        "ip_pools",
        sa.Column("id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("network_zone", sa.String(length=63), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("planning_pct", sa.Integer(), server_default="80", nullable=False),
        sa.Column("reserve_pct", sa.Integer(), server_default="0", nullable=False),
        sa.Column("lead_days", sa.Integer(), server_default="30", nullable=False),
        sa.Column(
            "alarm_pcts",
            postgresql.ARRAY(sa.Integer()),
            server_default="{70,80,90,100}",
            nullable=False,
        ),
        sa.Column("manual_rate_per_day", sa.Float(), nullable=True),
        _now(),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("lead_days >= 0", name=op.f("ck_ip_pools_lead_days")),
        sa.CheckConstraint("planning_pct BETWEEN 1 AND 100", name=op.f("ck_ip_pools_planning_pct")),
        sa.CheckConstraint("reserve_pct BETWEEN 0 AND 99", name=op.f("ck_ip_pools_reserve_pct")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ip_pools")),
        sa.UniqueConstraint("name", name=op.f("uq_ip_pools_name")),
    )
    op.create_table(
        "ip_pool_clusters",
        sa.Column("pool_id", sa.Integer(), nullable=False),
        sa.Column("cluster_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["cluster_id"],
            ["clusters.id"],
            name=op.f("fk_ip_pool_clusters_cluster_id_clusters"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["pool_id"],
            ["ip_pools.id"],
            name=op.f("fk_ip_pool_clusters_pool_id_ip_pools"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("pool_id", "cluster_id", name=op.f("pk_ip_pool_clusters")),
    )
    op.create_table(
        "ip_pool_versions",
        sa.Column("id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("pool_id", sa.Integer(), nullable=False),
        sa.Column("valid_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("family", sa.Integer(), nullable=False),
        sa.Column(
            "cidrs", postgresql.ARRAY(sa.String(length=64)), server_default="{}", nullable=False
        ),
        sa.Column("ranges", postgresql.ARRAY(sa.String(length=100)), nullable=False),
        sa.Column(
            "excluded", postgresql.ARRAY(sa.String(length=100)), server_default="{}", nullable=False
        ),
        sa.Column(
            "reserved", postgresql.ARRAY(sa.String(length=100)), server_default="{}", nullable=False
        ),
        sa.Column(
            "other_systems",
            postgresql.ARRAY(sa.String(length=100)),
            server_default="{}",
            nullable=False,
        ),
        sa.Column("created_by", sa.String(length=100), nullable=True),
        _now(),
        sa.ForeignKeyConstraint(
            ["pool_id"],
            ["ip_pools.id"],
            name=op.f("fk_ip_pool_versions_pool_id_ip_pools"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ip_pool_versions")),
        sa.UniqueConstraint(
            "pool_id", "valid_from", name=op.f("uq_ip_pool_versions_pool_id_valid_from")
        ),
    )
    op.create_table(
        "ip_snapshots",
        sa.Column("id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("pool_id", sa.Integer(), nullable=False),
        sa.Column("cluster_id", sa.Integer(), nullable=False),
        sa.Column("taken_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("complete", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "requested", postgresql.ARRAY(sa.String(length=45)), server_default="{}", nullable=False
        ),
        sa.Column(
            "assigned",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_by", sa.String(length=100), nullable=True),
        _now(),
        sa.CheckConstraint(
            "source IN ('manual', 'csv', 'collector')", name=op.f("ck_ip_snapshots_source")
        ),
        sa.ForeignKeyConstraint(
            ["cluster_id"],
            ["clusters.id"],
            name=op.f("fk_ip_snapshots_cluster_id_clusters"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["pool_id"],
            ["ip_pools.id"],
            name=op.f("fk_ip_snapshots_pool_id_ip_pools"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ip_snapshots")),
        sa.UniqueConstraint(
            "pool_id",
            "cluster_id",
            "taken_at",
            name=op.f("uq_ip_snapshots_pool_id_cluster_id_taken_at"),
        ),
    )
    op.create_index(op.f("ix_ip_snapshots_cluster_id"), "ip_snapshots", ["cluster_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_ip_snapshots_cluster_id"), table_name="ip_snapshots")
    op.drop_table("ip_snapshots")
    op.drop_table("ip_pool_versions")
    op.drop_table("ip_pool_clusters")
    op.drop_table("ip_pools")
    op.drop_table("app_group_mappings")
