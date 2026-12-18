"""Add resource recommendations.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JOB_TYPES = "type IN ('generate', 'import', 'delete_dataset', 'forecast', 'backtest')"
JOB_TYPES_WITH_OPTIMIZE = (
    "type IN ('generate', 'import', 'delete_dataset', 'forecast', 'backtest', 'optimize')"
)
REASONS = (
    "('below_request', 'above_request', 'fits', 'small_margin', 'no_request', 'throttled', "
    "'oom_kills', 'leak', 'growing', 'unstable', 'short_history', 'low_coverage', 'not_running', "
    "'not_measured')"
)


def upgrade() -> None:
    op.drop_constraint(op.f("ck_jobs_type"), "jobs")
    op.create_check_constraint(op.f("ck_jobs_type"), "jobs", JOB_TYPES_WITH_OPTIMIZE)
    op.create_table(
        "optimization_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("cluster_id", sa.Integer(), nullable=False),
        sa.Column("dataset_id", sa.Integer(), nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=True),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cpu_margin_pct", sa.Integer(), nullable=False),
        sa.Column("memory_margin_pct", sa.Integer(), nullable=False),
        sa.Column("min_coverage_pct", sa.Integer(), nullable=False),
        sa.Column("critical", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("cluster_cpu_request", sa.Double(), nullable=True),
        sa.Column("cluster_memory_request", sa.Double(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["cluster_id"],
            ["clusters.id"],
            name=op.f("fk_optimization_runs_cluster_id_clusters"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["datasets.id"],
            name=op.f("fk_optimization_runs_dataset_id_datasets"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["jobs.id"],
            name=op.f("fk_optimization_runs_job_id_jobs"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_optimization_runs")),
    )
    op.create_index(
        "ix_optimization_runs_dataset_id", "optimization_runs", ["dataset_id"], unique=False
    )
    op.create_index("ix_optimization_runs_job_id", "optimization_runs", ["job_id"], unique=False)
    op.create_index(
        "uq_optimization_runs_cluster",
        "optimization_runs",
        ["cluster_id", "dataset_id"],
        unique=True,
    )
    op.create_table(
        "resource_recommendations",
        sa.Column("id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("namespace", sa.String(length=63), nullable=False),
        sa.Column("workload_kind", sa.String(length=63), nullable=False),
        sa.Column("workload_name", sa.String(length=253), nullable=False),
        sa.Column("container", sa.String(length=63), nullable=False),
        sa.Column("replicas", sa.Double(), nullable=False),
        sa.Column("autoscaled", sa.Boolean(), nullable=False),
        sa.Column("critical", sa.Boolean(), nullable=False),
        sa.Column("days", sa.Double(), nullable=False),
        sa.Column("coverage_pct", sa.Double(), nullable=False),
        sa.Column("restarts", sa.Integer(), nullable=False),
        sa.Column("oom_kills", sa.Integer(), nullable=False),
        sa.Column("throttled_mean", sa.Double(), nullable=True),
        sa.Column("throttled_p95", sa.Double(), nullable=True),
        sa.Column("cpu_request", sa.Double(), nullable=True),
        sa.Column("cpu_limit", sa.Double(), nullable=True),
        sa.Column("cpu_decision", sa.String(length=16), nullable=False),
        sa.Column("cpu_reason", sa.String(length=32), nullable=False),
        sa.Column("cpu_recommended", sa.Double(), nullable=True),
        sa.Column("cpu_recommended_limit", sa.Double(), nullable=True),
        sa.Column("cpu_risk", sa.String(length=16), nullable=True),
        sa.Column("cpu_flags", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "cpu_usage", postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True
        ),
        sa.Column("cpu_gain", sa.Double(), nullable=False),
        sa.Column("memory_request", sa.Double(), nullable=True),
        sa.Column("memory_limit", sa.Double(), nullable=True),
        sa.Column("memory_decision", sa.String(length=16), nullable=False),
        sa.Column("memory_reason", sa.String(length=32), nullable=False),
        sa.Column("memory_recommended", sa.Double(), nullable=True),
        sa.Column("memory_recommended_limit", sa.Double(), nullable=True),
        sa.Column("memory_risk", sa.String(length=16), nullable=True),
        sa.Column("memory_flags", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "memory_usage",
            postgresql.JSONB(none_as_null=True, astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column("memory_gain", sa.Double(), nullable=False),
        sa.CheckConstraint(
            "cpu_decision IN ('reduce', 'increase', 'keep', 'none')",
            name=op.f("ck_resource_recommendations_cpu_decision"),
        ),
        sa.CheckConstraint(
            f"cpu_reason IN {REASONS}", name=op.f("ck_resource_recommendations_cpu_reason")
        ),
        sa.CheckConstraint(
            "cpu_risk IS NULL OR cpu_risk IN ('low', 'medium', 'high')",
            name=op.f("ck_resource_recommendations_cpu_risk"),
        ),
        sa.CheckConstraint(
            "memory_decision IN ('reduce', 'increase', 'keep', 'none')",
            name=op.f("ck_resource_recommendations_memory_decision"),
        ),
        sa.CheckConstraint(
            f"memory_reason IN {REASONS}", name=op.f("ck_resource_recommendations_memory_reason")
        ),
        sa.CheckConstraint(
            "memory_risk IS NULL OR memory_risk IN ('low', 'medium', 'high')",
            name=op.f("ck_resource_recommendations_memory_risk"),
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["optimization_runs.id"],
            name=op.f("fk_resource_recommendations_run_id_optimization_runs"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_resource_recommendations")),
    )
    op.create_index(
        "ix_resource_recommendations_run_id_namespace",
        "resource_recommendations",
        ["run_id", "namespace"],
        unique=False,
    )


def downgrade() -> None:
    op.execute("DELETE FROM jobs WHERE type = 'optimize'")
    op.drop_constraint(op.f("ck_jobs_type"), "jobs")
    op.create_check_constraint(op.f("ck_jobs_type"), "jobs", JOB_TYPES)
    op.drop_index(
        "ix_resource_recommendations_run_id_namespace", table_name="resource_recommendations"
    )
    op.drop_table("resource_recommendations")
    op.drop_index("uq_optimization_runs_cluster", table_name="optimization_runs")
    op.drop_index("ix_optimization_runs_job_id", table_name="optimization_runs")
    op.drop_index("ix_optimization_runs_dataset_id", table_name="optimization_runs")
    op.drop_table("optimization_runs")
