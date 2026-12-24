"""Namespace lifecycles: opening and closing rates, and how many more namespaces fit (ADR 016).

Creation times come from metadata.creationTimestamp. Namespaces deleted before the inventory began
are not known, so a rate from creation times alone describes the namespaces that exist; closings
are counted only while the inventory runs. Days count from the newest measurement, never from today.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.analytics.growth import projection

DAY = timedelta(days=1)
WINDOWS = (30, 90, 180, 365)
# Days ahead in which the planning limit is looked for.
HORIZON_DAYS = 3650


@dataclass(frozen=True)
class Life:
    namespace: str
    created: datetime
    first_seen: datetime
    last_seen: datetime


@dataclass(frozen=True)
class Inventory:
    since: datetime  # oldest inventory moment
    newest: datetime  # newest inventory moment
    current: tuple[Life, ...]
    closed: tuple[Life, ...]


def inventory(lives: Sequence[Life], interval: timedelta) -> Inventory | None:
    """A life ended when the newest moment is at least one interval after it was last seen: every
    batch lists all namespaces in scope, so a namespace missing from it is gone."""
    if not lives:
        return None
    newest = max(life.last_seen for life in lives)
    current = tuple(life for life in lives if newest - life.last_seen < interval)
    closed = tuple(life for life in lives if newest - life.last_seen >= interval)
    return Inventory(min(life.first_seen for life in lives), newest, current, closed)


@dataclass(frozen=True)
class Rate:
    window_days: int
    # Days of the window with a source: shorter when the source starts inside the window.
    covered_days: float
    events: int
    per_day: float | None  # None: no day of the window is covered

    @property
    def complete(self) -> bool:
        return self.covered_days >= self.window_days


def rate(
    events: Sequence[datetime], origin: datetime, window_days: int, source_start: datetime
) -> Rate:
    """Events per day in the window that ends at origin, over the days the source covers.

    Days without an event count as zero: the rate is events / covered days. Events at the start of
    the window are not in it; the event at origin is.
    """
    start = max(origin - window_days * DAY, source_start)
    covered = max(0.0, (origin - start) / DAY)
    count = sum(1 for moment in events if start < moment <= origin)
    return Rate(window_days, covered, count, count / covered if covered > 0 else None)


def openings(inv: Inventory, window_days: int) -> Rate:
    """New namespaces from creation times, those that closed later included. The oldest creation
    time is where the known history starts."""
    lives = (*inv.current, *inv.closed)
    created = [life.created for life in lives]
    return rate(created, inv.newest, window_days, min(created) if created else inv.newest)


def closings(inv: Inventory, window_days: int) -> Rate:
    """Ended lives, counted only while the inventory runs. The closing time is taken as the last
    time the namespace was seen; it ended before the next moment."""
    return rate([life.last_seen for life in inv.closed], inv.newest, window_days, inv.since)


def group_openings(inv: Inventory, groups: Mapping[str, Sequence[str]], window_days: int) -> Rate:
    """A group opens with its first environment: the earliest creation time of its namespaces."""
    created: dict[str, datetime] = {}
    for life in (*inv.current, *inv.closed):
        if life.namespace not in created or life.created < created[life.namespace]:
            created[life.namespace] = life.created
    firsts = [
        min(created[name] for name in members if name in created)
        for members in groups.values()
        if any(name in created for name in members)
    ]
    if not firsts:
        return Rate(window_days, 0.0, 0, None)
    return rate(firsts, inv.newest, window_days, min(firsts))


@dataclass(frozen=True)
class Room:
    resource: str
    present: float
    capacity: float
    limit: float  # planning limit: the earlier of threshold and reserve
    per_namespace: float | None
    fits: int | None  # whole namespaces below the limit; None when not known
    planning: projection.Crossing
    full: projection.Crossing  # 100 % of capacity


def room(
    resource: projection.Resource,
    *,
    threshold_pct: float,
    reserve_pct: float,
    opened_per_day: float | None,
    closed_per_day: float,
) -> Room:
    """Namespaces that fit, and the day the limit is reached if namespaces keep coming at the rate.

    Each new namespace adds `per_namespace`, each closed one frees as much; nothing else changes.
    """
    limit = projection.planning_limit(resource.capacity, threshold_pct, reserve_pct)
    fit = projection.groups_that_fit([resource], threshold_pct, reserve_pct)
    fits = fit.by_resource[resource.name]
    if resource.per_group is None or opened_per_day is None:
        unknown = projection.Crossing(projection.CrossingStatus.NO_DATA)
        planning = full = unknown
        if resource.capacity <= 0:
            planning = full = projection.Crossing(projection.CrossingStatus.NO_CAPACITY)
    else:
        growth = projection.Growth(
            new_per_day=opened_per_day, per_group=resource.per_group, closed_per_day=closed_per_day
        )
        path = projection.demand_path(resource.present, growth, HORIZON_DAYS)
        share = limit / resource.capacity if resource.capacity > 0 else 0.0
        planning = projection.first_crossing(path, resource.capacity, share)
        full = projection.first_crossing(path, resource.capacity, 1.0)
    return Room(
        resource.name,
        resource.present,
        resource.capacity,
        limit,
        resource.per_group,
        fits,
        planning,
        full,
    )
