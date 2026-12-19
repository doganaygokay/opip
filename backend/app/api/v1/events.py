"""Business events of the data that is shown for a cluster."""

from fastapi import APIRouter, status

from app.api.deps import SessionDep
from app.auth.dependencies import Require
from app.auth.permissions import Permission
from app.schemas.event import EventInput, EventRead, EventSuggestion
from app.services import events

router = APIRouter(prefix="/events", tags=["business events"])


@router.get("", summary="List events, oldest first", dependencies=[Require(None)])
def list_events(cluster_id: str, session: SessionDep) -> list[EventRead]:
    return events.list_events(session, cluster_id)


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Register an event",
    dependencies=[Require(Permission.EVENTS_EDIT)],
)
def create_event(data: EventInput, session: SessionDep) -> EventRead:
    return events.save_event(session, data)


@router.get(
    "/suggestions",
    summary="Find unusual days that no event explains",
    dependencies=[Require(Permission.EVENTS_VIEW)],
)
def suggest_events(cluster_id: str, session: SessionDep) -> list[EventSuggestion]:
    """Nothing is registered or corrected by this."""
    return events.suggest(session, cluster_id)


@router.put(
    "/{event_id}", summary="Replace an event", dependencies=[Require(Permission.EVENTS_EDIT)]
)
def replace_event(event_id: int, data: EventInput, session: SessionDep) -> EventRead:
    return events.save_event(session, data, event_id)


@router.delete(
    "/{event_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an event",
    dependencies=[Require(Permission.EVENTS_EDIT)],
)
def delete_event(event_id: int, session: SessionDep) -> None:
    events.delete_event(session, event_id)
