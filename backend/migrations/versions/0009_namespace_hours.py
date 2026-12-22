"""Hourly namespace totals, so that application groups read no raw points (ADR 015).

The table starts empty. Datasets with workload data get namespace_hours_pending_before; the data
worker fills their earlier hours day by day (app/ingestion/namespace_hours.py), outside this
migration, which must finish within the deadline of its Job.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "namespace_hours",
        sa.Column("dataset_id", sa.Integer(), nullable=False),
        sa.Column("cluster_id", sa.Integer(), nullable=False),
        sa.Column("metric_name", sa.String(length=64), nullable=False),
        sa.Column("namespace", sa.String(length=63), nullable=False),
        sa.Column("hour", sa.DateTime(timezone=True), nullable=False),
        sa.Column("total", sa.Float(), nullable=False),
        sa.Column("moments", sa.Integer(), nullable=False),
        sa.Column("first_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["cluster_id"],
            ["clusters.id"],
            name=op.f("fk_namespace_hours_cluster_id_clusters"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["datasets.id"],
            name=op.f("fk_namespace_hours_dataset_id_datasets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "dataset_id",
            "cluster_id",
            "metric_name",
            "namespace",
            "hour",
            name=op.f("pk_namespace_hours"),
        ),
    )
    op.create_index("ix_namespace_hours_cluster_id", "namespace_hours", ["cluster_id"])
    op.add_column(
        "datasets",
        sa.Column("namespace_hours_pending_before", sa.DateTime(timezone=True), nullable=True),
    )
    # Everything up to the hour after the newest workload measurement is still to be filled. The
    # data quality results hold that time, so no point table is read here.
    op.execute(
        "UPDATE datasets SET namespace_hours_pending_before = newest.hour"
        " FROM (SELECT dataset_id,"
        "  date_bin('1 hour', max(last_timestamp), TIMESTAMPTZ '1970-01-01 00:00:00+00')"
        "  + INTERVAL '1 hour' AS hour"
        "  FROM data_quality_results WHERE level = 'workload' GROUP BY dataset_id) AS newest"
        " WHERE datasets.id = newest.dataset_id"
    )


def downgrade() -> None:
    op.drop_column("datasets", "namespace_hours_pending_before")
    op.drop_index("ix_namespace_hours_cluster_id", table_name="namespace_hours")
    op.drop_table("namespace_hours")
