"""The stored history of a cluster as models read it: one average per hour."""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np
from sqlalchemy.orm import Session

from app.analytics.forecasting.events import FloatArray
from app.analytics.forecasting.models import InsufficientDataError
from app.core.errors import InvalidInputError
from app.ingestion.catalog import FORECAST_TARGETS, WORKERS
from app.models import Cluster, MetricLevel
from app.repositories import forecasts as repository
from app.repositories.history import Extent, extent

HOUR = timedelta(hours=1)
DAY = timedelta(days=1)


def stored_extent(session: Session, cluster: Cluster) -> Extent:
    stored = extent(session, [cluster.id], MetricLevel.CLUSTER)
    if stored is None:
        raise InvalidInputError("This cluster has no data yet")
    if stored.interval_seconds > 3600:
        raise InvalidInputError("Forecasts need measurements at least once an hour")
    return stored


@dataclass(frozen=True)
class History:
    """Whole days before the origin. Hours without a measurement are NaN."""

    first: datetime
    origin: datetime
    days: int
    hourly: Mapping[str, FloatArray]

    def latest(self, metric: str) -> float | None:
        """The newest hourly average, unless the metric stopped a day before the others."""
        values = self.hourly.get(metric)
        if values is None:
            return None
        measured = values[-24:][np.isfinite(values[-24:])]
        return float(measured[-1]) if len(measured) else None


def read_history(
    session: Session,
    cluster: Cluster,
    *,
    training_days: int | None = None,
    holdout_days: int = 0,
    metrics: Collection[str] = (*FORECAST_TARGETS, *set(FORECAST_TARGETS.values()), WORKERS),
) -> History:
    """History up to the newest full hour, or up to an earlier one to compare with what followed."""
    stored = stored_extent(session, cluster)
    # Whole hours only: an average of a part of an hour is not comparable.
    origin = stored.end.replace(minute=0, second=0, microsecond=0) - holdout_days * DAY
    days = (origin - stored.start) // DAY
    if training_days:
        days = min(days, training_days)
    if days < 1:
        raise InsufficientDataError("There is less than one day of history")
    first = origin - days * DAY
    hourly: dict[str, FloatArray] = {}
    for name, at, value in repository.cluster_averages(
        session,
        cluster_pk=cluster.id,
        dataset_pk=cluster.active_dataset_id or 0,
        metrics=list(metrics),
        start=first,
        end=origin,
        bucket_seconds=3600,
    ):
        values = hourly.setdefault(name, np.full(days * 24, np.nan))
        values[(at - first) // HOUR] = value
    return History(first, origin, days, hourly)
