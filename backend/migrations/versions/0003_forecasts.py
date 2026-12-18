"""Add forecasts and their job type.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


JOB_TYPES = "type IN ('generate', 'import', 'delete_dataset')"
JOB_TYPES_WITH_FORECAST = "type IN ('generate', 'import', 'delete_dataset', 'forecast')"


def upgrade() -> None:
    op.drop_constraint(op.f("ck_jobs_type"), "jobs")
    op.create_check_constraint(op.f("ck_jobs_type"), "jobs", JOB_TYPES_WITH_FORECAST)
    op.create_table(
        "forecasts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("cluster_id", sa.Integer(), nullable=False),
        sa.Column("dataset_id", sa.Integer(), nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=True),
        sa.Column("model", sa.String(length=32), nullable=False),
        sa.Column("horizon_days", sa.Integer(), nullable=False),
        sa.Column("headroom_pct", sa.Integer(), nullable=False),
        sa.Column("training_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("origin", sa.DateTime(timezone=True), nullable=False),
        sa.Column("nodes", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("warnings", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "model IN ('naive', 'seasonal_naive', 'linear', 'huber', 'theil_sen')",
            name=op.f("ck_forecasts_model"),
        ),
        sa.ForeignKeyConstraint(
            ["cluster_id"],
            ["clusters.id"],
            name=op.f("fk_forecasts_cluster_id_clusters"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["datasets.id"],
            name=op.f("fk_forecasts_dataset_id_datasets"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["job_id"], ["jobs.id"], name=op.f("fk_forecasts_job_id_jobs"), ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_forecasts")),
    )
    op.create_index(
        "ix_forecasts_cluster_id_created_at",
        "forecasts",
        ["cluster_id", "created_at"],
        unique=False,
    )
    op.create_index("ix_forecasts_dataset_id", "forecasts", ["dataset_id"], unique=False)
    op.create_index("ix_forecasts_job_id", "forecasts", ["job_id"], unique=False)
    op.create_table(
        "forecast_series",
        sa.Column("id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("forecast_id", sa.Uuid(), nullable=False),
        sa.Column("metric_name", sa.String(length=64), nullable=False),
        sa.Column("current", sa.Double(), nullable=False),
        sa.Column("capacity", sa.Double(), nullable=True),
        sa.Column("level", sa.Double(), nullable=False),
        sa.Column("growth_per_day", sa.Double(), nullable=False),
        sa.Column("growth_low", sa.Double(), nullable=True),
        sa.Column("growth_high", sa.Double(), nullable=True),
        sa.Column("pattern", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("coverage_pct", sa.Double(), nullable=False),
        sa.Column("interval_days", sa.Integer(), nullable=False),
        sa.Column("crossings", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("warnings", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(
            ["forecast_id"],
            ["forecasts.id"],
            name=op.f("fk_forecast_series_forecast_id_forecasts"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_forecast_series")),
    )
    op.create_index(
        "uq_forecast_series_metric", "forecast_series", ["forecast_id", "metric_name"], unique=True
    )
    op.create_table(
        "forecast_points",
        sa.Column("series_id", sa.Integer(), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("value", sa.Double(), nullable=False),
        sa.Column("lower_80", sa.Double(), nullable=True),
        sa.Column("upper_80", sa.Double(), nullable=True),
        sa.Column("lower_95", sa.Double(), nullable=True),
        sa.Column("upper_95", sa.Double(), nullable=True),
        sa.ForeignKeyConstraint(
            ["series_id"],
            ["forecast_series.id"],
            name=op.f("fk_forecast_points_series_id_forecast_series"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("series_id", "timestamp", name=op.f("pk_forecast_points")),
    )


def downgrade() -> None:
    op.drop_table("forecast_points")
    op.drop_index("uq_forecast_series_metric", table_name="forecast_series")
    op.drop_table("forecast_series")
    op.drop_index("ix_forecasts_job_id", table_name="forecasts")
    op.drop_index("ix_forecasts_dataset_id", table_name="forecasts")
    op.drop_index("ix_forecasts_cluster_id_created_at", table_name="forecasts")
    op.drop_table("forecasts")
    op.execute("DELETE FROM jobs WHERE type = 'forecast'")
    op.drop_constraint(op.f("ck_jobs_type"), "jobs")
    op.create_check_constraint(op.f("ck_jobs_type"), "jobs", JOB_TYPES)
