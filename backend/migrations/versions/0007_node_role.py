"""Add the role of a node to the identity of a series (ADR 014).

Every node series stored so far is of a worker node: version 1.0 of the data contract and the
collector's queries had worker nodes only.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-20
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

IDENTITY = ["dataset_id", "cluster_id", "metric_name", "node"]
REST = ["namespace", "workload_kind", "workload_name", "container"]


def upgrade() -> None:
    op.add_column(
        "metric_series",
        sa.Column("node_role", sa.String(length=16), server_default="", nullable=False),
    )
    op.execute("UPDATE metric_series SET node_role = 'worker' WHERE level = 'node'")
    op.drop_index("uq_metric_series_identity", table_name="metric_series")
    op.create_index(
        "uq_metric_series_identity",
        "metric_series",
        [*IDENTITY, "node_role", *REST],
        unique=True,
    )


def downgrade() -> None:
    # Fails while a node has series of two roles; delete those of the newer role first.
    op.drop_index("uq_metric_series_identity", table_name="metric_series")
    op.create_index("uq_metric_series_identity", "metric_series", [*IDENTITY, *REST], unique=True)
    op.drop_column("metric_series", "node_role")
