"""Add business events, backtests, and what forecasts need to use them.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JOB_TYPES = "type IN ('generate', 'import', 'delete_dataset', 'forecast')"
JOB_TYPES_WITH_BACKTEST = "type IN ('generate', 'import', 'delete_dataset', 'forecast', 'backtest')"
OLD_MODELS = "model IN ('naive', 'seasonal_naive', 'linear', 'huber', 'theil_sen')"
MODELS = (
    "model IN ('naive', 'seasonal_naive', 'exponential_smoothing', 'linear', 'huber', 'theil_sen')"
)


def upgrade() -> None:
    op.drop_constraint(op.f("ck_jobs_type"), "jobs")
    op.create_check_constraint(op.f("ck_jobs_type"), "jobs", JOB_TYPES_WITH_BACKTEST)
    op.drop_constraint(op.f("ck_forecasts_model"), "forecasts")
    op.create_check_constraint(
        op.f("ck_forecasts_model"), "forecasts", f"model = 'auto' OR {MODELS}"
    )
    op.create_table(
        "backtests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("cluster_id", sa.Integer(), nullable=False),
        sa.Column("dataset_id", sa.Integer(), nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=True),
        sa.Column("data_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("data_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("events", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("coverage", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("selections", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["cluster_id"],
            ["clusters.id"],
            name=op.f("fk_backtests_cluster_id_clusters"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["datasets.id"],
            name=op.f("fk_backtests_dataset_id_datasets"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["job_id"], ["jobs.id"], name=op.f("fk_backtests_job_id_jobs"), ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_backtests")),
    )
    op.create_index(
        "ix_backtests_cluster_id_created_at",
        "backtests",
        ["cluster_id", "created_at"],
        unique=False,
    )
    op.create_index("ix_backtests_dataset_id", "backtests", ["dataset_id"], unique=False)
    op.create_index("ix_backtests_job_id", "backtests", ["job_id"], unique=False)
    op.create_table(
        "business_events",
        sa.Column("id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("cluster_id", sa.Integer(), nullable=False),
        sa.Column("dataset_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("repeat_days", sa.Integer(), nullable=True),
        sa.Column("impacts", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("hypothetical", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(kind = 'seasonal') = (repeat_days IS NOT NULL)",
            name=op.f("ck_business_events_repeat_days"),
        ),
        sa.CheckConstraint(
            "kind IN ('pulse', 'step', 'ramp', 'seasonal', 'capacity')",
            name=op.f("ck_business_events_kind"),
        ),
        sa.CheckConstraint("ends_at > starts_at", name=op.f("ck_business_events_period")),
        sa.ForeignKeyConstraint(
            ["cluster_id"],
            ["clusters.id"],
            name=op.f("fk_business_events_cluster_id_clusters"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["datasets.id"],
            name=op.f("fk_business_events_dataset_id_datasets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_business_events")),
    )
    op.create_index(
        "ix_business_events_cluster_id_dataset_id",
        "business_events",
        ["cluster_id", "dataset_id"],
        unique=False,
    )
    op.create_index(
        "ix_business_events_dataset_id", "business_events", ["dataset_id"], unique=False
    )
    op.create_table(
        "backtest_results",
        sa.Column("id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("backtest_id", sa.Uuid(), nullable=False),
        sa.Column("metric_name", sa.String(length=64), nullable=False),
        sa.Column("model", sa.String(length=32), nullable=False),
        sa.Column("horizon_days", sa.Integer(), nullable=False),
        sa.Column("training_days", sa.Integer(), nullable=True),
        sa.Column("windows", sa.Integer(), nullable=False),
        sa.Column("independent", sa.Integer(), nullable=False),
        sa.Column("observations", sa.Integer(), nullable=False),
        sa.Column("mae", sa.Double(), nullable=False),
        sa.Column("rmse", sa.Double(), nullable=False),
        sa.Column("mape", sa.Double(), nullable=True),
        sa.Column("wape", sa.Double(), nullable=True),
        sa.Column("mase", sa.Double(), nullable=True),
        sa.Column("bias", sa.Double(), nullable=False),
        sa.Column("coverage_80", sa.Double(), nullable=True),
        sa.Column("coverage_95", sa.Double(), nullable=True),
        sa.Column("autocorrelation", sa.Double(), nullable=True),
        sa.Column("quantiles", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("tests", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.CheckConstraint(
            MODELS,
            name=op.f("ck_backtest_results_model"),
        ),
        sa.ForeignKeyConstraint(
            ["backtest_id"],
            ["backtests.id"],
            name=op.f("fk_backtest_results_backtest_id_backtests"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_backtest_results")),
    )
    op.create_index(
        "ix_backtest_results_lookup",
        "backtest_results",
        ["backtest_id", "metric_name", "horizon_days"],
        unique=False,
    )
    op.add_column("forecast_points", sa.Column("without_events", sa.Double(), nullable=True))
    op.add_column("forecast_series", sa.Column("model", sa.String(length=32), nullable=True))
    op.add_column(
        "forecast_series",
        sa.Column("selection", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column("forecast_series", sa.Column("slope", sa.Double(), nullable=True))
    op.add_column(
        "forecast_series",
        sa.Column(
            "effects",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'"),
            nullable=False,
        ),
    )
    op.add_column(
        "forecast_series",
        sa.Column(
            "capacity_effects",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'"),
            nullable=False,
        ),
    )
    op.add_column(
        "forecast_series",
        sa.Column("without_events", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    # Stored forecasts used one model for every metric, and no events.
    op.execute(
        "UPDATE forecast_series s SET model = f.model, slope = s.growth_per_day"
        " FROM forecasts f WHERE f.id = s.forecast_id"
    )
    op.alter_column("forecast_series", "model", nullable=False)
    op.alter_column("forecast_series", "slope", nullable=False)
    op.create_check_constraint(op.f("ck_forecast_series_model"), "forecast_series", MODELS)
    op.add_column(
        "forecasts",
        sa.Column(
            "events",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    # The previous version cannot show these.
    op.execute("DELETE FROM forecasts WHERE model IN ('auto', 'exponential_smoothing')")
    op.execute("DELETE FROM jobs WHERE type = 'backtest'")
    op.drop_constraint(op.f("ck_jobs_type"), "jobs")
    op.create_check_constraint(op.f("ck_jobs_type"), "jobs", JOB_TYPES)
    op.drop_constraint(op.f("ck_forecasts_model"), "forecasts")
    op.create_check_constraint(op.f("ck_forecasts_model"), "forecasts", OLD_MODELS)
    op.drop_column("forecasts", "events")
    op.drop_column("forecast_series", "without_events")
    op.drop_column("forecast_series", "capacity_effects")
    op.drop_column("forecast_series", "effects")
    op.drop_column("forecast_series", "slope")
    op.drop_column("forecast_series", "selection")
    op.drop_column("forecast_series", "model")
    op.drop_column("forecast_points", "without_events")
    op.drop_index("ix_backtest_results_lookup", table_name="backtest_results")
    op.drop_table("backtest_results")
    op.drop_index("ix_business_events_dataset_id", table_name="business_events")
    op.drop_index("ix_business_events_cluster_id_dataset_id", table_name="business_events")
    op.drop_table("business_events")
    op.drop_index("ix_backtests_job_id", table_name="backtests")
    op.drop_index("ix_backtests_dataset_id", table_name="backtests")
    op.drop_index("ix_backtests_cluster_id_created_at", table_name="backtests")
    op.drop_table("backtests")
