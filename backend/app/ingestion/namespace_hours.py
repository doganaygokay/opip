"""Keeps the hourly namespace totals of application groups (ADR 015) and the namespace lifecycles
(ADR 016) up to date.

Each imported batch recalculates the hours it delivered, in its own transaction. Data stored before
these totals existed is filled by the data worker when it has no job: one day of one dataset at a
time, newest first, so that a recent period is ready soonest. Both lock the dataset row first, so
they never write the same hours at the same time; both are safe to repeat.
"""

from datetime import datetime, timedelta

from sqlalchemy import Engine, func, select, update
from sqlalchemy.orm import Session

from app.models import DataQualityResult, Dataset, MetricLevel
from app.repositories import growth as repository

STEP = timedelta(days=1)


def refresh(
    session: Session, *, cluster_pk: int, dataset_pk: int, start: datetime, end: datetime
) -> None:
    """Recalculate the hours from start to end of one cluster in one dataset, and add the
    namespace lifecycles seen in that period."""
    session.execute(select(Dataset.id).where(Dataset.id == dataset_pk).with_for_update())
    repository.refresh_hours(
        session, cluster_pk=cluster_pk, dataset_pk=dataset_pk, start=start, end=end
    )
    repository.refresh_lifecycles(
        session, cluster_pk=cluster_pk, dataset_pk=dataset_pk, start=start, end=end
    )


def fill_next(engine: Engine) -> bool:
    """Fill one day of the earlier hours of one dataset. False when nothing is left to fill."""
    with Session(engine) as session, session.begin():
        found = session.execute(
            select(Dataset.id, Dataset.namespace_hours_pending_before)
            .where(Dataset.namespace_hours_pending_before.is_not(None))
            .order_by(Dataset.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        ).first()
        if found is None:
            return False
        dataset_pk, pending = found[0], found[1]
        assert pending is not None  # noqa: S101 (selected above)
        # Where the workload data of each cluster of the dataset starts, from the quality results.
        starts = dict(
            session.execute(
                select(DataQualityResult.cluster_id, func.min(DataQualityResult.first_timestamp))
                .where(
                    DataQualityResult.dataset_id == dataset_pk,
                    DataQualityResult.level == MetricLevel.WORKLOAD,
                )
                .group_by(DataQualityResult.cluster_id)
            ).all()
        )
        oldest = min((repository.hour_of(first) for first in starts.values()), default=pending)
        start = max(pending - STEP, oldest)
        if start < pending:
            for cluster_pk in sorted(starts):
                repository.refresh_hours(
                    session, cluster_pk=cluster_pk, dataset_pk=dataset_pk, start=start, end=pending
                )
        session.execute(
            update(Dataset)
            .where(Dataset.id == dataset_pk)
            .values(namespace_hours_pending_before=start if start > oldest else None)
        )
    return True
