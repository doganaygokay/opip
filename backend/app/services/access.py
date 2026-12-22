"""Login, sessions, roles and the permissions they give (ADR 013)."""

import hashlib
import secrets
import threading
import time
from collections import defaultdict, deque
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.auth.ldap import DirectoryUser, common_name
from app.auth.permissions import CLUSTER_WIDE, GLOBAL, NAMESPACED, Permission, with_implied
from app.auth.principal import EVERYTHING, Principal, Scope, everyone, valid_namespace_pattern
from app.core.config import Settings
from app.core.errors import ConflictError, InvalidInputError, NotFoundError
from app.models import AuditEvent, AuthSession, AuthUser, Cluster, Role, RoleGroup

ADMINISTRATOR = "Administrator"
# Last seen is written at most this often, so each request does not write.
_TOUCH_SECONDS = 60


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _now() -> datetime:
    return datetime.now(UTC)


def audit(session: Session, username: str | None, action: str, **detail: Any) -> None:
    session.add(AuditEvent(username=username, action=action, detail=detail))


# --- Sessions ---------------------------------------------------------------------------------


def start_session(session: Session, settings: Settings, user: DirectoryUser) -> str:
    """Store the user and their groups, open a session, and return the cookie value."""
    now = _now()
    session.execute(
        pg_insert(AuthUser)
        .values(
            username=user.username,
            display_name=user.display_name,
            email=user.email,
            groups=list(user.groups),
            first_login_at=now,
            last_login_at=now,
        )
        .on_conflict_do_update(
            index_elements=[AuthUser.username],
            set_={
                "display_name": user.display_name,
                "email": user.email,
                "groups": list(user.groups),
                "last_login_at": now,
            },
        )
    )
    token = secrets.token_urlsafe(32)
    session.add(
        AuthSession(
            token_hash=_hash(token),
            username=user.username,
            created_at=now,
            last_seen_at=now,
            expires_at=now + timedelta(hours=settings.session_hours),
        )
    )
    audit(session, user.username, "login", groups=len(user.groups))
    # Expired sessions of everyone go with each login; there is no other cleanup job.
    session.execute(delete(AuthSession).where(AuthSession.expires_at < now))
    session.commit()
    return token


def end_session(session: Session, token: str) -> None:
    stored = session.get(AuthSession, _hash(token))
    if stored is not None:
        audit(session, stored.username, "logout")
        session.delete(stored)
        session.commit()


def session_user(session: Session, settings: Settings, token: str) -> AuthUser | None:
    """The user of a valid session, or None when it is unknown, expired or idle too long."""
    stored = session.get(AuthSession, _hash(token))
    if stored is None:
        return None
    now = _now()
    idle = timedelta(minutes=settings.session_idle_minutes)
    if stored.expires_at <= now or stored.last_seen_at + idle <= now:
        session.delete(stored)
        session.commit()
        return None
    user = session.get(AuthUser, stored.username)
    if user is None or not user.enabled:
        return None
    if (now - stored.last_seen_at).total_seconds() >= _TOUCH_SECONDS:
        stored.last_seen_at = now
        session.commit()
    return user


# --- Permissions ------------------------------------------------------------------------------


def _matches(role: Role, groups: set[str]) -> bool:
    return any(common_name(item.group_name).lower() in groups for item in role.groups)


def principal(session: Session, settings: Settings, user: AuthUser) -> Principal:
    """Permissions of a user: the roles of their groups, or all for configured administrators."""
    admins = {name.lower() for name in settings.auth_admin_users}
    if user.username in admins:
        return everyone(user.username, user.display_name)
    groups = {common_name(item).lower() for item in user.groups}
    roles = session.scalars(select(Role).options(selectinload(Role.groups)).order_by(Role.name))
    grants: dict[Permission, Scope] = {}
    names: list[str] = []
    for role in roles:
        if not _matches(role, groups):
            continue
        names.append(role.name)
        if role.built_in:
            return everyone(user.username, user.display_name)
        scope = Scope(
            frozenset(role.clusters) if role.clusters else None,
            tuple(role.namespaces) if role.namespaces else None,
        )
        for item in with_implied({Permission(value) for value in role.permissions}):
            limited = EVERYTHING if item in GLOBAL else scope
            grants[item] = grants[item].union(limited) if item in grants else limited
    return Principal(user.username, user.display_name, tuple(user.groups), grants, tuple(names))


# --- Failed logins ----------------------------------------------------------------------------


class LoginThrottle:
    """Locks a user name or an address after too many wrong passwords. Kept in memory: the API runs
    as one replica, and a restart only ends a lock early."""

    def __init__(self, failures: int, minutes: int) -> None:
        self.failures = failures
        self.window = minutes * 60
        self._seen: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _recent(self, key: str, now: float) -> deque[float]:
        seen = self._seen[key]
        while seen and seen[0] <= now - self.window:
            seen.popleft()
        return seen

    def locked(self, *keys: str) -> bool:
        now = time.monotonic()
        with self._lock:
            return any(len(self._recent(key, now)) >= self.failures for key in keys)

    def failed(self, *keys: str) -> None:
        now = time.monotonic()
        with self._lock:
            for key in keys:
                self._recent(key, now).append(now)

    def succeeded(self, key: str) -> None:
        with self._lock:
            self._seen.pop(key, None)


# --- Roles ------------------------------------------------------------------------------------


def list_roles(session: Session) -> Sequence[Role]:
    return session.scalars(
        select(Role).options(selectinload(Role.groups)).order_by(Role.built_in.desc(), Role.name)
    ).all()


def get_role(session: Session, role_id: int) -> Role:
    role = session.scalars(
        select(Role).options(selectinload(Role.groups)).where(Role.id == role_id)
    ).first()
    if role is None:
        raise NotFoundError(f"Role {role_id} does not exist")
    return role


def _clean(session: Session, values: dict[str, Any]) -> dict[str, Any]:
    permissions = {Permission(item) for item in values["permissions"]}
    namespaces = sorted({item.strip().lower() for item in values["namespaces"] if item.strip()})
    for item in namespaces:
        if not valid_namespace_pattern(item):
            raise InvalidInputError(f"Namespace pattern {item} is not valid")
    if namespaces and permissions - NAMESPACED:
        # Cluster totals and the rest would show what the other namespaces use.
        wide = sorted(item.value for item in permissions & CLUSTER_WIDE)
        raise InvalidInputError(
            "A role limited to namespaces can only view resource optimization and application "
            "groups; remove " + ", ".join(wide)
        )
    clusters = sorted(set(values["clusters"]))
    if clusters:
        known = set(
            session.scalars(select(Cluster.cluster_id).where(Cluster.cluster_id.in_(clusters)))
        )
        missing = [item for item in clusters if item not in known]
        if missing:
            raise InvalidInputError("Unknown clusters: " + ", ".join(missing))
    groups = sorted({item.strip() for item in values["groups"] if item.strip()}, key=str.lower)
    return {
        "name": values["name"].strip(),
        "description": (values.get("description") or "").strip() or None,
        "permissions": sorted(item.value for item in permissions),
        "clusters": clusters,
        "namespaces": namespaces,
        "groups": groups,
    }


def save_role(
    session: Session, by: str, values: dict[str, Any], role_id: int | None = None
) -> Role:
    cleaned = _clean(session, values)
    if role_id is None:
        role = Role()
        session.add(role)
    else:
        role = get_role(session, role_id)
        if role.built_in:
            # Only who gets it can change; it always has every permission on all data.
            cleaned = {"groups": cleaned["groups"]}
    groups = cleaned.pop("groups")
    for key, value in cleaned.items():
        setattr(role, key, value)
    role.groups = [RoleGroup(group_name=name) for name in groups]
    audit(session, by, "role_saved" if role_id else "role_created", role=role.name, groups=groups)
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise ConflictError("A role with this name already exists") from error
    return get_role(session, role.id)


def delete_role(session: Session, by: str, role_id: int) -> None:
    role = get_role(session, role_id)
    if role.built_in:
        raise ConflictError("The administrator role cannot be deleted")
    audit(session, by, "role_deleted", role=role.name)
    session.delete(role)
    session.commit()


def list_users(session: Session, settings: Settings) -> list[tuple[AuthUser, Principal, int]]:
    """Everyone who signed in, newest first, with what they may do and their open sessions."""
    now = _now()
    sessions = dict(
        session.execute(
            select(AuthSession.username, func.count())
            .where(AuthSession.expires_at > now)
            .group_by(AuthSession.username)
        ).all()
    )
    users = session.scalars(select(AuthUser).order_by(AuthUser.last_login_at.desc()).limit(500))
    return [
        (user, principal(session, settings, user), sessions.get(user.username, 0)) for user in users
    ]


def end_sessions_of(session: Session, by: str, username: str) -> None:
    session.execute(delete(AuthSession).where(AuthSession.username == username))
    audit(session, by, "sessions_ended", user=username)
    session.commit()


def audit_events(session: Session, limit: int, offset: int) -> tuple[Sequence[AuditEvent], int]:
    total = session.scalar(select(func.count()).select_from(AuditEvent)) or 0
    events = session.scalars(
        select(AuditEvent).order_by(AuditEvent.id.desc()).limit(limit).offset(offset)
    ).all()
    return events, total
