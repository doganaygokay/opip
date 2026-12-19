"""Business events: registration, and their translation for the models."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics.forecasting.changes import Change, find_changes
from app.analytics.forecasting.events import Event, Shape, ShapeKind
from app.auth.principal import in_scope
from app.core.errors import InvalidInputError, NotFoundError
from app.ingestion.catalog import FORECAST_TARGETS, WORKERS
from app.models import BusinessEvent, Cluster, EventKind
from app.schemas.event import EventInput, EventRead, EventSuggestion
from app.services.clusters import get_cluster
from app.services.training import DAY, read_history

_SHAPES = {
    EventKind.PULSE: ShapeKind.PULSE,
    EventKind.SEASONAL: ShapeKind.PULSE,
    EventKind.STEP: ShapeKind.STEP,
    EventKind.RAMP: ShapeKind.RAMP,
}
# Suggestions of different metrics this close together are the same event.
SAME_EVENT_DAYS = 2


def to_read(event: BusinessEvent) -> EventRead:
    return EventRead(
        id=event.id,
        cluster_id=event.cluster.cluster_id,
        name=event.name,
        description=event.description,
        kind=EventKind(event.kind),
        starts_at=event.starts_at,
        ends_at=event.ends_at,
        repeat_days=event.repeat_days,
        impacts=event.impacts,
        hypothetical=event.hypothetical,
    )


def events_of(session: Session, cluster: Cluster) -> Sequence[BusinessEvent]:
    """Events of the data that is shown for the cluster, oldest first."""
    return session.scalars(
        select(BusinessEvent)
        .where(
            BusinessEvent.cluster_id == cluster.id,
            BusinessEvent.dataset_id == cluster.active_dataset_id,
        )
        .order_by(BusinessEvent.starts_at, BusinessEvent.id)
    ).all()


def list_events(session: Session, slug: str) -> list[EventRead]:
    return [to_read(event) for event in events_of(session, get_cluster(session, slug))]


def save_event(session: Session, data: EventInput, event_id: int | None = None) -> EventRead:
    cluster = get_cluster(session, data.cluster_id)
    if event_id is None:
        if cluster.active_dataset_id is None:
            raise InvalidInputError(
                "This cluster has no data yet, so an event has nothing to explain"
            )
        event = BusinessEvent(cluster_id=cluster.id, dataset_id=cluster.active_dataset_id)
        session.add(event)
    else:
        event = _event(session, event_id)
        if event.cluster_id != cluster.id:
            raise InvalidInputError("An event cannot move to another cluster")
    for field, value in data.model_dump(exclude={"cluster_id"}).items():
        setattr(event, field, value)
    session.commit()
    session.refresh(event)
    return to_read(event)


def delete_event(session: Session, event_id: int) -> None:
    session.delete(_event(session, event_id))
    session.commit()


def _event(session: Session, event_id: int) -> BusinessEvent:
    event = session.get(BusinessEvent, event_id)
    if event is None or event.cluster is None or not in_scope(event.cluster.cluster_id):
        raise NotFoundError("This event does not exist")
    return event


def chosen(
    session: Session, cluster: Cluster, event_ids: Sequence[int] | None
) -> list[BusinessEvent]:
    """The given events, or all that are not hypothetical."""
    events = events_of(session, cluster)
    if event_ids is None:
        return [event for event in events if not event.hypothetical]
    if missing := set(event_ids) - {event.id for event in events}:
        raise InvalidInputError(f"This cluster has no event {min(missing)}")
    return [event for event in events if event.id in event_ids]


def model_events(
    events: Sequence[BusinessEvent], metric: str, origin: datetime
) -> tuple[Event, ...]:
    """Events that change demand, with the expected change of one metric."""
    return tuple(
        Event(event.id, event.name, _shape(event, kind, origin), event.impacts.get(metric))
        for event in events
        if (kind := _SHAPES.get(EventKind(event.kind)))
    )


def capacity_events(events: Sequence[BusinessEvent], origin: datetime) -> tuple[Event, ...]:
    """Events that change the number of worker nodes; the amount is that number."""
    return tuple(
        Event(
            event.id,
            event.name,
            _shape(event, ShapeKind.PULSE if event.ends_at else ShapeKind.STEP, origin),
            event.impacts[WORKERS],
        )
        for event in events
        if event.kind == EventKind.CAPACITY
    )


def _shape(event: BusinessEvent, kind: ShapeKind, origin: datetime) -> Shape:
    end = event.ends_at
    return Shape(
        kind,
        (event.starts_at - origin) / DAY,
        None if end is None else (end - origin) / DAY,
        event.repeat_days,
    )


@dataclass
class _Found:
    change: Change
    changes: dict[str, float]


def suggest(session: Session, slug: str) -> list[EventSuggestion]:
    """Unusual days of requests and pods that no registered event explains, oldest first."""
    cluster = get_cluster(session, slug)
    history = read_history(session, cluster, metrics=FORECAST_TARGETS)
    registered = [
        (event.starts_at - history.first) / DAY
        for event in events_of(session, cluster)
        if event.kind != EventKind.CAPACITY
    ]
    registered += [
        (event.ends_at - history.first) / DAY
        for event in events_of(session, cluster)
        if event.ends_at and event.kind != EventKind.CAPACITY
    ]
    found: list[_Found] = []
    for metric in FORECAST_TARGETS:
        if metric not in history.hourly:
            continue
        for change in find_changes(history.hourly[metric]):
            if any(abs(change.start_day - day) <= SAME_EVENT_DAYS for day in registered):
                continue
            same = next(
                (
                    item
                    for item in found
                    if item.change.permanent == change.permanent
                    and abs(item.change.start_day - change.start_day) <= SAME_EVENT_DAYS
                    and metric not in item.changes
                ),
                None,
            )
            if same:
                same.changes[metric] = change.amount
            else:
                found.append(_Found(change, {metric: change.amount}))
    found.sort(key=lambda item: item.change.start_day)
    return [
        EventSuggestion(
            kind=EventKind.STEP if item.change.end_day is None else EventKind.PULSE,
            starts_at=history.first + item.change.start_day * DAY,
            ends_at=None
            if item.change.end_day is None
            else history.first + item.change.end_day * DAY,
            changes=item.changes,
        )
        for item in found
    ]
