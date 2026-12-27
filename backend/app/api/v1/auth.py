"""Login, the signed-in user, and the administration of roles (ADR 013)."""

import logging
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from app.api.deps import Limit, Offset, SessionDep, SettingsDep
from app.auth.dependencies import COOKIE, Public, Require, current_principal
from app.auth.ldap import Directory, DirectoryUnavailableError, DirectoryUser
from app.auth.permissions import GROUPS, Permission
from app.auth.principal import Principal
from app.core.config import Settings, get_settings
from app.models import AuthUser, Role
from app.schemas.auth import (
    AuditRead,
    LoginRequest,
    LoginState,
    Me,
    PermissionGroup,
    RoleRead,
    RoleWrite,
    ScopeRead,
    UserRead,
)
from app.schemas.cluster import Page
from app.services import access

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["access"])


class Authenticator:
    """The directory; replaced in tests."""

    def authenticate(
        self, settings: Settings, username: str, password: str
    ) -> DirectoryUser | None:
        return Directory(settings).authenticate(username, password)


def get_authenticator() -> Authenticator:
    return Authenticator()


AuthenticatorDep = Annotated[Authenticator, Depends(get_authenticator)]


def _me(principal: Principal) -> Me:
    return Me(
        username=principal.username,
        display_name=principal.display_name,
        groups=list(principal.groups),
        roles=list(principal.roles),
        permissions={
            permission: ScopeRead(
                clusters=None if scope.clusters is None else sorted(scope.clusters),
                namespaces=None if scope.namespaces is None else list(scope.namespaces),
            )
            for permission, scope in sorted(principal.grants.items())
        },
        login=get_settings().auth_mode,
    )


@router.get("/state", summary="Whether a login is needed", dependencies=[Public])
def login_state(settings: SettingsDep) -> LoginState:
    return LoginState(
        login=settings.auth_mode,
        brand_name=settings.brand_name or None,
        brand_logo=_logo(settings) is not None,
    )


LOGO_TYPES = {".png": "image/png", ".svg": "image/svg+xml", ".webp": "image/webp"}
LOGO_MAX_BYTES = 512 * 1024


def _logo(settings: Settings) -> Path | None:
    """The configured logo when it is a readable file of an allowed type and size."""
    path = settings.brand_logo_file
    if path is None or path.suffix.lower() not in LOGO_TYPES:
        return None
    try:
        return path if path.is_file() and path.stat().st_size <= LOGO_MAX_BYTES else None
    except OSError:
        return None


@router.get("/logo", summary="The organisation's logo for the login page", dependencies=[Public])
def logo(settings: SettingsDep) -> Response:
    path = _logo(settings)
    if path is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No logo is configured")
    return Response(
        path.read_bytes(),
        media_type=LOGO_TYPES[path.suffix.lower()],
        headers={
            # An SVG may hold scripts: shown as an image they never run, opened alone they may not.
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "public, max-age=3600",
        },
    )


@router.post(
    "/login", summary="Sign in with the directory user and password", dependencies=[Public]
)
def login(
    data: LoginRequest,
    request: Request,
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
    authenticator: AuthenticatorDep,
) -> Me:
    if settings.auth_mode != "ldap":
        raise HTTPException(status.HTTP_409_CONFLICT, "Login is not enabled")
    username = data.username.lower()
    throttle: access.LoginThrottle = request.app.state.login_throttle
    if throttle.locked(username):
        access.audit(session, username, "login_locked")
        session.commit()
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many failed attempts. Try again later.",
        )
    try:
        user = authenticator.authenticate(settings, data.username, data.password)
    except DirectoryUnavailableError as error:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "The directory cannot be reached"
        ) from error
    if user is None:
        throttle.failed(username)
        access.audit(session, username, "login_failed")
        session.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong user name or password")
    throttle.succeeded(username)
    token = access.start_session(session, settings, user)
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(settings.session_hours * 3600),
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/",
    )
    stored = session.get(AuthUser, user.username)
    assert stored is not None  # noqa: S101 - written just above
    return _me(access.principal(session, settings, stored))


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Sign out",
    dependencies=[Public],
)
def logout(request: Request, response: Response, session: SessionDep) -> None:
    token = request.cookies.get(COOKIE)
    if token:
        access.end_session(session, token)
    response.delete_cookie(COOKIE, path="/")


@router.get("/me", summary="The signed-in user and what they may do")
def me(principal: Annotated[Principal, Require(None)]) -> Me:
    return _me(principal)


@router.get(
    "/permissions",
    summary="Permissions a role can give, by area",
    dependencies=[Require(Permission.ACCESS_MANAGE)],
)
def permissions() -> list[PermissionGroup]:
    return [PermissionGroup(area=area, permissions=items) for area, items in GROUPS.items()]


def _role(role: Role) -> RoleRead:
    return RoleRead(
        id=role.id,
        name=role.name,
        description=role.description,
        permissions=[Permission(item) for item in role.permissions],
        clusters=list(role.clusters),
        namespaces=list(role.namespaces),
        groups=[item.group_name for item in role.groups],
        built_in=role.built_in,
        updated_at=role.updated_at,
    )


Admin = Annotated[Principal, Require(Permission.ACCESS_MANAGE)]


@router.get("/roles", summary="List roles")
def list_roles(session: SessionDep, _admin: Admin) -> list[RoleRead]:
    return [_role(role) for role in access.list_roles(session)]


@router.post("/roles", status_code=status.HTTP_201_CREATED, summary="Create a role")
def create_role(data: RoleWrite, session: SessionDep, admin: Admin) -> RoleRead:
    return _role(access.save_role(session, admin.username, data.model_dump()))


@router.put("/roles/{role_id}", summary="Replace a role")
def replace_role(role_id: int, data: RoleWrite, session: SessionDep, admin: Admin) -> RoleRead:
    return _role(access.save_role(session, admin.username, data.model_dump(), role_id))


@router.delete("/roles/{role_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a role")
def delete_role(role_id: int, session: SessionDep, admin: Admin) -> None:
    access.delete_role(session, admin.username, role_id)


@router.get("/users", summary="Everyone who signed in, with their groups and roles")
def list_users(session: SessionDep, settings: SettingsDep, _admin: Admin) -> list[UserRead]:
    return [
        UserRead(
            username=user.username,
            display_name=user.display_name,
            email=user.email,
            groups=list(user.groups),
            roles=list(principal.roles),
            permissions=sorted(principal.grants),
            first_login_at=user.first_login_at,
            last_login_at=user.last_login_at,
            open_sessions=sessions,
        )
        for user, principal, sessions in access.list_users(session, settings)
    ]


@router.post(
    "/users/{username}/end-sessions",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Sign a user out everywhere",
)
def end_sessions(username: str, session: SessionDep, admin: Admin) -> None:
    access.end_sessions_of(session, admin.username, username.lower())


@router.get("/audit", summary="Sign-ins and changes of access, newest first")
def audit(
    session: SessionDep, _admin: Admin, limit: Limit = 50, offset: Offset = 0
) -> Page[AuditRead]:
    events, total = access.audit_events(session, limit, offset)
    return Page[AuditRead](
        items=[AuditRead.model_validate(event) for event in events],
        total=total,
        limit=limit,
        offset=offset,
    )


__all__ = ["current_principal", "router"]
