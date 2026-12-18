"""Add jobs, datasets, imports, metric storage, data quality and cluster data sources.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("type", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="queued", nullable=False),
        sa.Column("dedupe_key", sa.String(length=200), nullable=True),
        sa.Column("params", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("progress", sa.Double(), server_default="0", nullable=False),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column(
            "cancel_requested", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("worker_id", sa.String(length=100), nullable=True),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'failed', 'cancelled')",
            name=op.f("ck_jobs_status"),
        ),
        sa.CheckConstraint(
            "type IN ('generate', 'import', 'delete_dataset')", name=op.f("ck_jobs_type")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_jobs")),
    )
    op.create_index(
        "ix_jobs_active_created_at",
        "jobs",
        ["created_at"],
        unique=False,
        postgresql_where=sa.text("status IN ('queued', 'running')"),
    )
    op.create_index("ix_jobs_created_at", "jobs", ["created_at"], unique=False)
    op.create_index(
        "uq_jobs_active_dedupe_key",
        "jobs",
        ["dedupe_key"],
        unique=True,
        postgresql_where=sa.text("status IN ('queued', 'running')"),
    )
    op.create_table(
        "datasets",
        sa.Column("id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("uid", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("cluster_id", sa.Integer(), nullable=True),
        sa.Column("parameters", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("job_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(kind = 'real') = (cluster_id IS NOT NULL)",
            name=op.f("ck_datasets_real_belongs_to_cluster"),
        ),
        sa.CheckConstraint("kind IN ('synthetic', 'real')", name=op.f("ck_datasets_kind")),
        sa.ForeignKeyConstraint(
            ["cluster_id"],
            ["clusters.id"],
            name=op.f("fk_datasets_cluster_id_clusters"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["job_id"], ["jobs.id"], name=op.f("fk_datasets_job_id_jobs"), ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_datasets")),
        sa.UniqueConstraint("uid", name=op.f("uq_datasets_uid")),
    )
    op.create_index(
        "uq_datasets_real_cluster_id",
        "datasets",
        ["cluster_id"],
        unique=True,
        postgresql_where=sa.text("kind = 'real'"),
    )
    op.create_table(
        "data_quality_results",
        sa.Column("cluster_id", sa.Integer(), nullable=False),
        sa.Column("dataset_id", sa.Integer(), nullable=False),
        sa.Column("level", sa.String(length=16), nullable=False),
        sa.Column(
            "computed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("first_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("interval_seconds", sa.Integer(), nullable=False),
        sa.Column("series_count", sa.Integer(), nullable=False),
        sa.Column("expected_records", sa.BigInteger(), nullable=False),
        sa.Column("actual_records", sa.BigInteger(), nullable=False),
        sa.Column("suspect_records", sa.BigInteger(), nullable=False),
        sa.Column("gap_count", sa.Integer(), nullable=False),
        sa.Column("gaps", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("missing_metrics", postgresql.ARRAY(sa.String()), nullable=False),
        sa.ForeignKeyConstraint(
            ["cluster_id"],
            ["clusters.id"],
            name=op.f("fk_data_quality_results_cluster_id_clusters"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["datasets.id"],
            name=op.f("fk_data_quality_results_dataset_id_datasets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "cluster_id", "dataset_id", "level", name=op.f("pk_data_quality_results")
        ),
    )
    op.create_index(
        op.f("ix_data_quality_results_dataset_id"),
        "data_quality_results",
        ["dataset_id"],
        unique=False,
    )
    op.create_table(
        "import_batches",
        sa.Column("id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("cluster_id", sa.Integer(), nullable=False),
        sa.Column("dataset_id", sa.Integer(), nullable=True),
        sa.Column("job_id", sa.Uuid(), nullable=True),
        sa.Column("batch_id", sa.String(length=200), nullable=False),
        sa.Column("manifest_sha256", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("records_read", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("records_imported", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("records_duplicate", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("records_invalid", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column(
            "invalid_samples",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "finished_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('imported', 'rejected')", name=op.f("ck_import_batches_status")
        ),
        sa.ForeignKeyConstraint(
            ["cluster_id"],
            ["clusters.id"],
            name=op.f("fk_import_batches_cluster_id_clusters"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["datasets.id"],
            name=op.f("fk_import_batches_dataset_id_datasets"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["job_id"], ["jobs.id"], name=op.f("fk_import_batches_job_id_jobs"), ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_import_batches")),
    )
    op.create_index(
        op.f("ix_import_batches_dataset_id"), "import_batches", ["dataset_id"], unique=False
    )
    op.create_index(
        "ix_import_batches_finished_at", "import_batches", ["finished_at"], unique=False
    )
    op.create_index(
        "uq_import_batches_manifest",
        "import_batches",
        ["cluster_id", "batch_id", "manifest_sha256"],
        unique=True,
    )
    op.create_table(
        "metric_series",
        sa.Column("id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("dataset_id", sa.Integer(), nullable=False),
        sa.Column("cluster_id", sa.Integer(), nullable=False),
        sa.Column("level", sa.String(length=16), nullable=False),
        sa.Column("metric_name", sa.String(length=64), nullable=False),
        sa.Column("node", sa.String(length=253), server_default="", nullable=False),
        sa.Column("namespace", sa.String(length=63), server_default="", nullable=False),
        sa.Column("workload_kind", sa.String(length=63), server_default="", nullable=False),
        sa.Column("workload_name", sa.String(length=253), server_default="", nullable=False),
        sa.Column("container", sa.String(length=63), server_default="", nullable=False),
        sa.CheckConstraint(
            "level IN ('cluster', 'node', 'workload')", name=op.f("ck_metric_series_level")
        ),
        sa.ForeignKeyConstraint(
            ["cluster_id"],
            ["clusters.id"],
            name=op.f("fk_metric_series_cluster_id_clusters"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["datasets.id"],
            name=op.f("fk_metric_series_dataset_id_datasets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_metric_series")),
    )
    op.create_index("ix_metric_series_cluster_id", "metric_series", ["cluster_id"], unique=False)
    op.create_index(
        "uq_metric_series_identity",
        "metric_series",
        [
            "dataset_id",
            "cluster_id",
            "metric_name",
            "node",
            "namespace",
            "workload_kind",
            "workload_name",
            "container",
        ],
        unique=True,
    )
    op.create_table(
        "cluster_metrics",
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("value", sa.Double(), nullable=False),
        sa.Column("series_id", sa.Integer(), nullable=False),
        sa.Column("batch_id", sa.Integer(), nullable=False),
        sa.Column("suspect", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.ForeignKeyConstraint(
            ["series_id"],
            ["metric_series.id"],
            name=op.f("fk_cluster_metrics_series_id_metric_series"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("series_id", "timestamp", name=op.f("pk_cluster_metrics")),
    )
    op.create_table(
        "imported_files",
        sa.Column("id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("batch_id", sa.Integer(), nullable=False),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("level", sa.String(length=16), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("interval_seconds", sa.Integer(), nullable=False),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["batch_id"],
            ["import_batches.id"],
            name=op.f("fk_imported_files_batch_id_import_batches"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_imported_files")),
    )
    op.create_index("uq_imported_files_path", "imported_files", ["batch_id", "path"], unique=True)
    op.create_table(
        "node_metrics",
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("value", sa.Double(), nullable=False),
        sa.Column("series_id", sa.Integer(), nullable=False),
        sa.Column("batch_id", sa.Integer(), nullable=False),
        sa.Column("suspect", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.ForeignKeyConstraint(
            ["series_id"],
            ["metric_series.id"],
            name=op.f("fk_node_metrics_series_id_metric_series"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("series_id", "timestamp", name=op.f("pk_node_metrics")),
    )
    op.create_table(
        "workload_metrics",
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("value", sa.Double(), nullable=False),
        sa.Column("series_id", sa.Integer(), nullable=False),
        sa.Column("batch_id", sa.Integer(), nullable=False),
        sa.Column("suspect", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.ForeignKeyConstraint(
            ["series_id"],
            ["metric_series.id"],
            name=op.f("fk_workload_metrics_series_id_metric_series"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("series_id", "timestamp", name=op.f("pk_workload_metrics")),
    )
    op.add_column(
        "clusters",
        sa.Column("timezone", sa.String(length=64), server_default="UTC", nullable=False),
    )
    op.add_column(
        "clusters",
        sa.Column("source_type", sa.String(length=16), server_default="synthetic", nullable=False),
    )
    op.add_column("clusters", sa.Column("folder_path", sa.Text(), nullable=True))
    op.add_column(
        "clusters",
        sa.Column("auto_import", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column(
        "clusters",
        sa.Column("import_interval_minutes", sa.Integer(), server_default="15", nullable=False),
    )
    op.add_column(
        "clusters", sa.Column("last_import_success_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "clusters", sa.Column("last_import_failure_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "clusters", sa.Column("cpu_warning_pct", sa.Integer(), server_default="80", nullable=False)
    )
    op.add_column(
        "clusters",
        sa.Column("memory_warning_pct", sa.Integer(), server_default="80", nullable=False),
    )
    op.add_column(
        "clusters", sa.Column("pod_warning_pct", sa.Integer(), server_default="80", nullable=False)
    )
    op.add_column(
        "clusters", sa.Column("headroom_pct", sa.Integer(), server_default="20", nullable=False)
    )
    op.add_column(
        "clusters", sa.Column("min_coverage_pct", sa.Integer(), server_default="90", nullable=False)
    )
    op.add_column(
        "clusters", sa.Column("hardware", postgresql.JSONB(astext_type=sa.Text()), nullable=True)
    )
    op.add_column("clusters", sa.Column("active_dataset_id", sa.Integer(), nullable=True))
    op.create_index(
        op.f("ix_clusters_active_dataset_id"), "clusters", ["active_dataset_id"], unique=False
    )
    op.create_foreign_key(
        op.f("fk_clusters_active_dataset_id_datasets"),
        "clusters",
        "datasets",
        ["active_dataset_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_check_constraint(
        op.f("ck_clusters_source_type"),
        "clusters",
        "source_type IN ('synthetic', 'local_folder', 'shared_folder')",
    )
    op.create_check_constraint(
        op.f("ck_clusters_folder_path_required"),
        "clusters",
        "source_type = 'synthetic' OR folder_path IS NOT NULL",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_clusters_folder_path_required"), "clusters", type_="check")
    op.drop_constraint(op.f("ck_clusters_source_type"), "clusters", type_="check")
    op.drop_constraint(
        op.f("fk_clusters_active_dataset_id_datasets"), "clusters", type_="foreignkey"
    )
    op.drop_index(op.f("ix_clusters_active_dataset_id"), table_name="clusters")
    op.drop_column("clusters", "active_dataset_id")
    op.drop_column("clusters", "hardware")
    op.drop_column("clusters", "min_coverage_pct")
    op.drop_column("clusters", "headroom_pct")
    op.drop_column("clusters", "pod_warning_pct")
    op.drop_column("clusters", "memory_warning_pct")
    op.drop_column("clusters", "cpu_warning_pct")
    op.drop_column("clusters", "last_import_failure_at")
    op.drop_column("clusters", "last_import_success_at")
    op.drop_column("clusters", "import_interval_minutes")
    op.drop_column("clusters", "auto_import")
    op.drop_column("clusters", "folder_path")
    op.drop_column("clusters", "source_type")
    op.drop_column("clusters", "timezone")
    op.drop_table("workload_metrics")
    op.drop_table("node_metrics")
    op.drop_index("uq_imported_files_path", table_name="imported_files")
    op.drop_table("imported_files")
    op.drop_table("cluster_metrics")
    op.drop_index("uq_metric_series_identity", table_name="metric_series")
    op.drop_index("ix_metric_series_cluster_id", table_name="metric_series")
    op.drop_table("metric_series")
    op.drop_index("uq_import_batches_manifest", table_name="import_batches")
    op.drop_index("ix_import_batches_finished_at", table_name="import_batches")
    op.drop_index(op.f("ix_import_batches_dataset_id"), table_name="import_batches")
    op.drop_table("import_batches")
    op.drop_index(op.f("ix_data_quality_results_dataset_id"), table_name="data_quality_results")
    op.drop_table("data_quality_results")
    op.drop_index(
        "uq_datasets_real_cluster_id",
        table_name="datasets",
        postgresql_where=sa.text("kind = 'real'"),
    )
    op.drop_table("datasets")
    op.drop_index(
        "uq_jobs_active_dedupe_key",
        table_name="jobs",
        postgresql_where=sa.text("status IN ('queued', 'running')"),
    )
    op.drop_index("ix_jobs_created_at", table_name="jobs")
    op.drop_index(
        "ix_jobs_active_created_at",
        table_name="jobs",
        postgresql_where=sa.text("status IN ('queued', 'running')"),
    )
    op.drop_table("jobs")
