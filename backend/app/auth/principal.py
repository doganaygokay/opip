"""Who is asking, what they may do, and which data the current request may touch."""

import re
from contextvars import ContextVar
from dataclasses import dataclass, field
from fnmatch import fnmatchcase

from sqlalchemy import ColumnElement, false, or_, true
from sqlalchemy.orm import InstrumentedAttribute

from app.auth.permissions import GLOBAL, Permission


@dataclass(frozen=True)
class Scope:
    """Data that a permission covers. None means all."""

    clusters: frozenset[str] | None = None
    namespaces: tuple[str, ...] | None = None

    def union(self, other: "Scope") -> "Scope":
        clusters = (
            None
            if self.clusters is None or other.clusters is None
            else self.clusters | other.clusters
        )
        namespaces = (
            None
            if self.namespaces is None or other.namespaces is None
            else tuple(sorted(set(self.namespaces) | set(other.namespaces)))
        )
        return Scope(clusters, namespaces)

    def allows_cluster(self, slug: str) -> bool:
        return self.clusters is None or slug in self.clusters

    def namespace_condition(
        self, column: ColumnElement[str] | InstrumentedAttribute[str]
    ) -> ColumnElement[bool]:
        """SQL that keeps the namespaces of this scope."""
        if self.namespaces is None:
            return true()
        if not self.namespaces:
            return false()
        return or_(*(column.like(like_pattern(item), escape="\\") for item in self.namespaces))


def in_scope(cluster_slug: str | None, namespace: str | None = None) -> bool:
    """Whether the running request may see this cluster (and namespace)."""
    scope = current_scope.get()
    if cluster_slug is None or not scope.allows_cluster(cluster_slug):
        return False
    if namespace is None or scope.namespaces is None:
        return True
    return any(fnmatchcase(namespace, pattern) for pattern in scope.namespaces)


EVERYTHING = Scope()
NOTHING = Scope(frozenset(), ())


@dataclass(frozen=True)
class Principal:
    username: str
    display_name: str | None = None
    groups: tuple[str, ...] = ()
    grants: dict[Permission, Scope] = field(default_factory=dict)
    roles: tuple[str, ...] = ()

    def can(self, permission: Permission) -> bool:
        return permission in self.grants

    def scope(self, permission: Permission | None) -> Scope:
        """The data one permission covers; without a permission, everything any of them covers."""
        if permission is not None:
            return self.grants.get(permission, NOTHING)
        result: Scope | None = None
        for permission_, scope in self.grants.items():
            if permission_ in GLOBAL:
                continue
            result = scope if result is None else result.union(scope)
        return result or NOTHING


def everyone(username: str, display_name: str | None = None) -> Principal:
    """All permissions on all data: the administrator, or anyone when login is off."""
    return Principal(
        username,
        display_name,
        grants=dict.fromkeys(Permission, EVERYTHING),
        roles=("Administrator",),
    )


# The scope of the running request, set by the permission check of its route. Services read it;
# outside a request (workers, tests of services) there is no limit.
current_scope: ContextVar[Scope] = ContextVar("current_scope", default=EVERYTHING)


_NAMESPACE_PATTERN = re.compile(r"^[a-z0-9*]([a-z0-9*-]{0,98}[a-z0-9*])?$")


def valid_namespace_pattern(value: str) -> bool:
    return bool(_NAMESPACE_PATTERN.fullmatch(value))


def like_pattern(glob: str) -> str:
    """A namespace pattern with * as SQL LIKE. Namespaces cannot contain % or _, but escape them."""
    escaped = glob.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return escaped.replace("*", "%")
