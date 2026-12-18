from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models import Cluster


def list_clusters(session: Session, *, limit: int, offset: int) -> tuple[Sequence[Cluster], int]:
    """Return one page of clusters ordered by identifier, and the total row count."""
    total = session.scalar(select(func.count()).select_from(Cluster)) or 0
    clusters = session.scalars(
        select(Cluster)
        .options(selectinload(Cluster.group), selectinload(Cluster.active_dataset))
        .order_by(Cluster.cluster_id)
        .limit(limit)
        .offset(offset)
    ).all()
    return clusters, total
