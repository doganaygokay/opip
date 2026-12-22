"""EgressIP pools defined by hand, their snapshots, and when they run out (ADR 015).

OPIP only reads what it is given: it never assigns an address or touches a cluster. Without an IPAM
the free addresses are the ones OPIP sees free, not a promise that they can be allocated.
"""

import csv
import io
from collections import defaultdict
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from functools import reduce
from math import ceil

from sqlalchemy import Select, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.analytics.growth import ippool
from app.analytics.growth.projection import Crossing
from app.auth.principal import in_scope
from app.core.errors import ConflictError, InvalidInputError, NotFoundError
from app.models import (
    Cluster,
    IpPool,
    IpPoolCluster,
    IpPoolVersion,
    IpSnapshot,
    SnapshotSource,
    SourceType,
)
from app.schemas.growth import CrossingRead, PlanningRead
from app.schemas.network import (
    FlowRead,
    OccupancyRead,
    PoolAddresses,
    PoolForecast,
    PoolRead,
    PoolWrite,
    RateCase,
    SnapshotCsv,
    SnapshotRead,
    SnapshotWrite,
    VersionRead,
)
from app.services.access import audit
from app.services.growth import DAYS_PER_MONTH

DAY = timedelta(days=1)


def _now() -> datetime:
    return datetime.now(UTC)


def _definition(version: IpPoolVersion | PoolAddresses) -> ippool.PoolDefinition:
    return ippool.PoolDefinition(
        ranges=tuple(version.ranges),
        cidrs=tuple(version.cidrs),
        excluded=tuple(version.excluded),
        reserved=tuple(version.reserved),
        other_systems=tuple(version.other_systems),
    )


def _usable(addresses: IpPoolVersion | PoolAddresses) -> ippool.AddressSet:
    try:
        return ippool.usable(_definition(addresses))
    except ippool.InvalidPoolError as error:
        raise InvalidInputError(str(error)) from error


def _slugs(pool: IpPool) -> list[str]:
    return sorted(item.cluster.cluster_id for item in pool.clusters)


def _visible(pool: IpPool) -> bool:
    """A shared pool shows the addresses of all its clusters: only for who may see all of them."""
    return all(in_scope(slug) for slug in _slugs(pool))


def _query() -> Select[IpPool]:
    return select(IpPool).options(
        selectinload(IpPool.clusters).selectinload(IpPoolCluster.cluster),
        selectinload(IpPool.versions),
    )


def _get(session: Session, pool_id: int) -> IpPool:
    pool = session.scalars(_query().where(IpPool.id == pool_id)).first()
    if pool is None or not _visible(pool):
        raise NotFoundError(f"Pool {pool_id} does not exist")
    return pool


def _read(session: Session, pool: IpPool) -> PoolRead:
    count = session.scalar(
        select(func.count()).select_from(IpSnapshot).where(IpSnapshot.pool_id == pool.id)
    )
    return PoolRead(
        id=pool.id,
        name=pool.name,
        network_zone=pool.network_zone,
        description=pool.description,
        enabled=pool.enabled,
        clusters=_slugs(pool),
        synthetic=any(SourceType(item.cluster.source_type).is_synthetic for item in pool.clusters),
        planning_pct=pool.planning_pct,
        reserve_pct=pool.reserve_pct,
        lead_days=pool.lead_days,
        alarm_pcts=sorted(pool.alarm_pcts),
        manual_rate_per_day=pool.manual_rate_per_day,
        versions=[
            VersionRead.model_validate(
                {
                    **{
                        key: getattr(item, key)
                        for key in VersionRead.model_fields
                        if key != "capacity"
                    },
                    "capacity": str(_usable(item).size),
                }
            )
            for item in pool.versions
        ],
        snapshots=count or 0,
        updated_at=pool.updated_at,
    )


def list_pools(session: Session) -> list[PoolRead]:
    pools = session.scalars(_query().order_by(IpPool.name)).all()
    return [_read(session, pool) for pool in pools if _visible(pool)]


def get_pool(session: Session, pool_id: int) -> PoolRead:
    return _read(session, _get(session, pool_id))


def _clusters(session: Session, slugs: list[str]) -> list[Cluster]:
    found = list(session.scalars(select(Cluster).where(Cluster.cluster_id.in_(slugs))))
    missing = sorted(set(slugs) - {item.cluster_id for item in found})
    if missing:
        raise InvalidInputError("Unknown clusters: " + ", ".join(missing))
    kinds = {SourceType(item.source_type).is_synthetic for item in found}
    if len(kinds) > 1:
        raise InvalidInputError("A pool cannot mix synthetic and real clusters")
    return found


def _current(pool: IpPool, at: datetime) -> IpPoolVersion | None:
    valid = [item for item in pool.versions if item.valid_from <= at]
    return valid[-1] if valid else (pool.versions[0] if pool.versions else None)


def _overlaps(
    session: Session, pool_id: int | None, zone: str | None, addresses: ippool.AddressSet
) -> None:
    """Pools of one network zone may not share addresses; other zones may reuse them."""
    others = session.scalars(_query().where(IpPool.network_zone.is_not_distinct_from(zone))).all()
    for other in others:
        if other.id == pool_id:
            continue
        version = _current(other, _now())
        if version is None or version.family != addresses.family:
            continue
        common = addresses.difference(addresses.difference(_usable(version)))
        if common.size:
            raise InvalidInputError(
                f"Addresses of this pool are also in pool {other.name} of the same network zone"
            )


def _apply(session: Session, pool: IpPool, by: str, data: PoolWrite) -> None:
    clusters = _clusters(session, data.clusters)
    addresses = _usable(data.addresses)
    _overlaps(session, pool.id, data.network_zone, addresses)
    for key in (
        "name",
        "network_zone",
        "description",
        "enabled",
        "planning_pct",
        "reserve_pct",
        "lead_days",
        "manual_rate_per_day",
    ):
        setattr(pool, key, getattr(data, key))
    pool.alarm_pcts = sorted(set(data.alarm_pcts))
    pool.clusters = [IpPoolCluster(cluster_id=item.id, cluster=item) for item in clusters]
    valid_from = data.addresses.valid_from or _now()
    latest = pool.versions[-1] if pool.versions else None
    fields = ("cidrs", "ranges", "excluded", "reserved", "other_systems")
    changed = latest is None or any(
        list(getattr(latest, key)) != list(getattr(data.addresses, key)) for key in fields
    )
    if changed:
        if latest is not None and valid_from <= latest.valid_from:
            raise InvalidInputError("A new definition must hold from after the current one")
        pool.versions.append(
            IpPoolVersion(
                valid_from=valid_from,
                family=addresses.family or 4,
                created_by=by,
                **{key: list(getattr(data.addresses, key)) for key in fields},
            )
        )


def _commit(session: Session) -> None:
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise ConflictError("A pool with this name already exists") from error


def create_pool(session: Session, by: str, data: PoolWrite) -> PoolRead:
    pool = IpPool(versions=[], clusters=[])
    _apply(session, pool, by, data)
    session.add(pool)
    audit(session, by, "ip_pool_created", pool=data.name)
    _commit(session)
    return get_pool(session, pool.id)


def update_pool(session: Session, by: str, pool_id: int, data: PoolWrite) -> PoolRead:
    pool = _get(session, pool_id)
    _apply(session, pool, by, data)
    audit(session, by, "ip_pool_saved", pool=data.name)
    _commit(session)
    return get_pool(session, pool.id)


def delete_pool(session: Session, by: str, pool_id: int) -> None:
    pool = _get(session, pool_id)
    audit(session, by, "ip_pool_deleted", pool=pool.name)
    session.delete(pool)
    session.commit()


# --- Snapshots --------------------------------------------------------------------------------


def _addresses(values: list[str]) -> None:
    for value in values:
        try:
            ippool.AddressSet.parse([value])
        except ippool.InvalidPoolError as error:
            raise InvalidInputError(str(error)) from error
        if "/" in value or "-" in value:
            raise InvalidInputError(f"{value} is not a single address")


def _store_snapshot(
    session: Session, by: str, pool: IpPool, data: SnapshotWrite, source: SnapshotSource
) -> IpSnapshot:
    members = {item.cluster.cluster_id: item.cluster for item in pool.clusters}
    if data.cluster_id not in members:
        raise InvalidInputError(f"Cluster {data.cluster_id} does not draw from this pool")
    _addresses([*data.requested, *data.assigned])
    if data.taken_at > _now() + timedelta(minutes=5):
        raise InvalidInputError("A snapshot cannot be taken in the future")
    snapshot = session.scalars(
        select(IpSnapshot).where(
            IpSnapshot.pool_id == pool.id,
            IpSnapshot.cluster_id == members[data.cluster_id].id,
            IpSnapshot.taken_at == data.taken_at,
        )
    ).first()
    if snapshot is None:
        snapshot = IpSnapshot(
            pool_id=pool.id, cluster_id=members[data.cluster_id].id, taken_at=data.taken_at
        )
        session.add(snapshot)
    # The same moment again replaces it: repeating an import changes nothing.
    snapshot.source = source.value
    snapshot.complete = data.complete
    snapshot.requested = sorted(set(data.requested))
    snapshot.assigned = dict(sorted(data.assigned.items()))
    snapshot.note = data.note
    snapshot.created_by = by
    snapshot.cluster = members[data.cluster_id]
    return snapshot


def _snapshot_read(item: IpSnapshot) -> SnapshotRead:
    return SnapshotRead(
        id=item.id,
        cluster_id=item.cluster.cluster_id,
        taken_at=item.taken_at,
        source=item.source,
        complete=item.complete,
        requested=len(item.requested),
        assigned=len(item.assigned),
        note=item.note,
        created_by=item.created_by,
    )


def add_snapshot(session: Session, by: str, pool_id: int, data: SnapshotWrite) -> SnapshotRead:
    pool = _get(session, pool_id)
    snapshot = _store_snapshot(session, by, pool, data, SnapshotSource.MANUAL)
    audit(session, by, "ip_snapshot_saved", pool=pool.name, cluster=data.cluster_id)
    session.commit()
    session.refresh(snapshot)
    return _snapshot_read(snapshot)


def import_csv(session: Session, by: str, pool_id: int, data: SnapshotCsv) -> list[SnapshotRead]:
    """One snapshot per cluster and moment of the file."""
    pool = _get(session, pool_id)
    grouped: dict[tuple[str, datetime], SnapshotWrite] = {}
    reader = csv.reader(io.StringIO(data.text))
    for number, row in enumerate(reader, start=1):
        cells = [cell.strip() for cell in row]
        if not cells or not any(cells) or cells[0] == "cluster_id":
            continue
        if len(cells) < 4:
            raise InvalidInputError(f"Line {number} needs cluster_id, taken_at, address and state")
        cluster, moment, address, state = cells[:4]
        try:
            taken_at = datetime.fromisoformat(moment)
        except ValueError as error:
            raise InvalidInputError(f"Line {number}: {moment} is not a time") from error
        if taken_at.tzinfo is None:
            raise InvalidInputError(f"Line {number}: the time needs a time zone")
        key = (cluster, taken_at)
        item = grouped.setdefault(
            key, SnapshotWrite(cluster_id=cluster, taken_at=taken_at, complete=data.complete)
        )
        if state == "requested":
            item.requested.append(address)
        elif state == "assigned":
            item.assigned[address] = cells[4] if len(cells) > 4 else ""
        else:
            raise InvalidInputError(f"Line {number}: state must be requested or assigned")
    if not grouped:
        raise InvalidInputError("The file has no addresses")
    stored = [
        _store_snapshot(session, by, pool, item, SnapshotSource.CSV) for item in grouped.values()
    ]
    audit(session, by, "ip_snapshots_imported", pool=pool.name, snapshots=len(stored))
    session.commit()
    return [_snapshot_read(item) for item in stored]


def _snapshots(session: Session, pool: IpPool) -> list[IpSnapshot]:
    return list(
        session.scalars(
            select(IpSnapshot)
            .options(selectinload(IpSnapshot.cluster))
            .where(IpSnapshot.pool_id == pool.id)
            .order_by(IpSnapshot.taken_at.desc())
        )
    )


def list_snapshots(session: Session, pool_id: int) -> list[SnapshotRead]:
    return [_snapshot_read(item) for item in _snapshots(session, _get(session, pool_id))]


def delete_snapshot(session: Session, by: str, pool_id: int, snapshot_id: int) -> None:
    pool = _get(session, pool_id)
    snapshot = session.get(IpSnapshot, snapshot_id)
    if snapshot is None or snapshot.pool_id != pool.id:
        raise NotFoundError(f"Snapshot {snapshot_id} does not exist")
    audit(session, by, "ip_snapshot_deleted", pool=pool.name)
    session.delete(snapshot)
    session.commit()


# --- Forecast ---------------------------------------------------------------------------------


def timeline(by_cluster: dict[str, list[ippool.Snapshot]]) -> list[ippool.Snapshot]:
    """The pool at every moment a cluster was read: the newest snapshot of each cluster until then,
    united. Moments before every cluster has one are left out."""
    moments = sorted({item.taken_at for items in by_cluster.values() for item in items})
    result: list[ippool.Snapshot] = []
    for moment in moments:
        latest = []
        for items in by_cluster.values():
            before = [item for item in items if item.taken_at <= moment]
            if not before:
                break
            latest.append(max(before, key=lambda item: item.taken_at))
        else:
            result.append(replace(reduce(ippool.Snapshot.merged, latest), taken_at=moment))
    return result


def _crossing_read(pct: float, found: Crossing, origin: datetime) -> CrossingRead:
    return CrossingRead(
        pct=pct,
        status=found.status.value,
        day=found.day,
        at=None if found.day is None else origin + found.day * DAY,
    )


def _share(pct: float) -> Callable[[int], int]:
    def limit(capacity: int) -> int:
        return ippool.threshold_count(capacity, pct)

    return limit


def _case(
    name: str,
    rate: float | None,
    source: str,
    pool: IpPool,
    occupied: int,
    capacities: list[int],
    origin: datetime,
) -> RateCase:
    crossings = [
        _crossing_read(
            pct,
            ippool.days_to(
                occupied,
                rate,
                capacities,
                _share(pct),
            ),
            origin,
        )
        for pct in sorted(pool.alarm_pcts)
    ]
    planned = ippool.days_to(
        occupied,
        rate,
        capacities,
        lambda capacity: ippool.limit_count(capacity, pool.planning_pct, pool.reserve_pct),
    )
    request_day = None if planned.day is None else planned.day - pool.lead_days
    return RateCase(
        name=name,
        net_per_day=rate,
        source=source,
        crossings=crossings,
        planning=PlanningRead(
            limit=ippool.limit_count(capacities[0], pool.planning_pct, pool.reserve_pct)
            if capacities
            else 0,
            status=planned.status.value,
            day=planned.day,
            at=None if planned.day is None else origin + planned.day * DAY,
            request_by_day=request_day,
            request_by=None if request_day is None else origin + request_day * DAY,
            overdue=request_day is not None and request_day < 0,
        ),
    )


def forecast(
    session: Session,
    pool_id: int,
    *,
    horizon_days: int,
    new_groups_per_month: float | None = None,
    ips_per_new_group: float | None = None,
    existing_groups_ips_per_month: float = 0,
    reclaimed_per_month: float = 0,
) -> PoolForecast:
    pool = _get(session, pool_id)
    stored = _snapshots(session, pool)
    by_cluster: dict[str, list[ippool.Snapshot]] = defaultdict(list)
    for item in stored:
        by_cluster[item.cluster.cluster_id].append(
            ippool.Snapshot(item.taken_at, frozenset(item.requested), item.assigned, item.complete)
        )
    clusters = _slugs(pool)
    missing = [slug for slug in clusters if slug not in by_cluster]
    states = [] if missing else timeline({slug: by_cluster[slug] for slug in clusters})
    complete = [item for item in states if item.complete]
    origin = complete[-1].taken_at if complete else None
    version = _current(pool, origin or _now())
    read = _read(session, pool)
    empty_flow = FlowRead(given=0, returned=0, days=0, pairs=0, net_per_day=None)
    if version is None or origin is None:
        return PoolForecast(
            pool=read,
            origin=None,
            age_days=None,
            occupancy=None,
            flow=empty_flow,
            capacity_changes=[],
            cases=[],
            clusters_without_snapshot=missing,
        )
    usable = _usable(version)
    # Capacity of every day of the horizon: a later version moves it on its first day.
    capacities = []
    changes: list[tuple[int, str]] = []
    later = [item for item in pool.versions if item.valid_from > origin]
    sizes = [(ceil((item.valid_from - origin) / DAY), _usable(item).size) for item in later]
    for day in range(horizon_days + 1):
        size = usable.size
        for start, value in sizes:
            if start <= day:
                size = value
        capacities.append(size)
    changes = [(day, str(size)) for day, size in sizes if day <= horizon_days]
    now = ippool.occupancy(complete[-1], usable)
    flow = ippool.flows(complete, usable)
    direct, source = flow.net_per_day, "snapshots"
    if direct is None and pool.manual_rate_per_day is not None:
        direct, source = pool.manual_rate_per_day, "manual"
    if direct is None:
        source = "none"
    cases = [_case("direct", direct, source, pool, now.occupied, capacities, origin)]
    if new_groups_per_month is not None and ips_per_new_group is not None:
        groups_rate = (
            new_groups_per_month * ips_per_new_group
            + existing_groups_ips_per_month
            - reclaimed_per_month
        ) / DAYS_PER_MONTH
        cases.append(_case("groups", groups_rate, "groups", pool, now.occupied, capacities, origin))
    return PoolForecast(
        pool=read,
        origin=origin,
        age_days=(_now() - origin) / DAY,
        occupancy=OccupancyRead(
            capacity=str(now.capacity),
            occupied=now.occupied,
            free=str(now.free),
            requested=now.requested,
            assigned=now.assigned,
            requested_not_assigned=now.requested_not_assigned,
            status_only=now.status_only,
            outside=list(now.outside),
        ),
        flow=FlowRead(
            given=flow.given,
            returned=flow.returned,
            days=flow.days,
            pairs=flow.pairs,
            net_per_day=flow.net_per_day,
        ),
        capacity_changes=changes,
        cases=cases,
        clusters_without_snapshot=[],
    )
