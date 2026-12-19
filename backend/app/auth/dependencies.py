"""The check in front of every route: who is asking, and may they.

Every route of the API declares exactly one of `Require(permission)`, `Require(None)` (anyone signed
in) or `Public`; a test fails for a route without. The check is async so that the scope it sets is
seen by the route, which FastAPI runs in a thread with a copy of this context.
"""

from collections.abc import Awaitable, Callable
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import ORMExecuteState, Session, sessionmaker, with_loader_criteria

from app.auth.permissions import Permission
from app.auth.principal import Principal, current_scope, everyone
from app.core.config import get_settings
from app.models import Cluster
from app.services import access

COOKIE = "opip_session"
LOCAL_USER = "local"


def _lookup(request: Request, token: str) -> Principal | None:
    factory: sessionmaker[Session] = request.app.state.session_factory
    settings = get_settings()
    with factory() as session:
        user = access.session_user(session, settings, token)
        return None if user is None else access.principal(session, settings, user)


async def current_principal(request: Request) -> Principal:
    cached: Principal | None = getattr(request.state, "principal", None)
    if cached is not None:
        return cached
    if get_settings().auth_mode == "none":
        found: Principal | None = everyone(LOCAL_USER)
    else:
        token = request.cookies.get(COOKIE)
        found = await run_in_threadpool(_lookup, request, token) if token else None
    if found is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in to continue")
    request.state.principal = found
    return found


def Require(permission: Permission | None) -> Any:
    """Allow the route to holders of the permission (None: anyone signed in) and limit its data."""

    async def check(request: Request) -> Principal:
        principal = await current_principal(request)
        if permission is not None and not principal.can(permission):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have permission for this")
        current_scope.set(principal.scope(permission))
        return principal

    check.opip_access = permission or "signed-in"  # type: ignore[attr-defined]
    return Depends(check)


async def _public() -> None:
    return None


_public.opip_access = "public"  # type: ignore[attr-defined]
Public: Any = Depends(_public)

PrincipalDep = Annotated[Principal, Depends(current_principal)]


def limit_to_scope(state: ORMExecuteState) -> None:
    """Hide clusters outside the scope of the request from every ORM query of the API."""
    clusters = current_scope.get().clusters
    if clusters is None or not state.is_select:
        return
    state.statement = state.statement.options(
        with_loader_criteria(
            Cluster, Cluster.cluster_id.in_(sorted(clusters)), include_aliases=True
        )
    )


def access_of(dependency: Callable[..., Awaitable[Any]]) -> str | None:
    value: str | None = getattr(dependency, "opip_access", None)
    return value
