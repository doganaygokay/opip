"""Namespaces of one application seen as one group, and the events in the life of a group.

Order of rules for a namespace: a manual mapping, then an application id the user allowed, then the
suffix rule. Only the last suffix is removed: `my-dev-api-test` belongs to `my-dev-api`.
"""

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Literal

ENVIRONMENTS = ("dev", "test", "uat", "preprod")
SUFFIX = re.compile(r"^(?P<group>[a-z0-9]([a-z0-9-]*[a-z0-9])?)-(?P<env>dev|test|uat|preprod)$")
# The collector's default exclusion (ansible/roles/opip_collect/defaults/main.yml).
SYSTEM = re.compile(r"^(openshift|kube)(-.*)?$|^default$")

Source = Literal["manual", "app_id", "suffix"]
_RANK: dict[Source, int] = {"manual": 0, "app_id": 1, "suffix": 2}


@dataclass(frozen=True)
class ManualMapping:
    namespace: str
    group: str
    environment: str


@dataclass(frozen=True)
class Conflict:
    """Namespaces that claim one environment of a group; the first by rule, then by name, wins."""

    group: str
    environment: str
    namespaces: tuple[str, ...]


@dataclass(frozen=True)
class Grouping:
    # Group to environment to namespace.
    groups: dict[str, dict[str, str]]
    unmatched: tuple[str, ...]
    system: tuple[str, ...]
    conflicts: tuple[Conflict, ...]
    source_of: dict[str, Source] = field(default_factory=dict)

    def membership(self) -> dict[str, tuple[str, str]]:
        """Namespace to group and environment, for the namespaces that won."""
        return {
            namespace: (group, environment)
            for group, environments in self.groups.items()
            for environment, namespace in environments.items()
        }


def classify(
    namespaces: Iterable[str],
    manual: Sequence[ManualMapping] = (),
    app_ids: Mapping[str, tuple[str, str]] | None = None,
) -> Grouping:
    by_hand = {item.namespace: (item.group, item.environment) for item in manual}
    allowed = app_ids or {}
    claims: dict[tuple[str, str], list[tuple[int, str]]] = defaultdict(list)
    source_of: dict[str, Source] = {}
    unmatched: list[str] = []
    system: list[str] = []
    for namespace in sorted(set(namespaces)):
        source: Source
        if namespace in by_hand:
            source, target = "manual", by_hand[namespace]
        elif namespace in allowed:
            source, target = "app_id", allowed[namespace]
        elif SYSTEM.fullmatch(namespace):
            system.append(namespace)
            continue
        elif found := SUFFIX.fullmatch(namespace):
            source, target = "suffix", (found["group"], found["env"])
        else:
            unmatched.append(namespace)
            continue
        source_of[namespace] = source
        claims[target].append((_RANK[source], namespace))

    groups: dict[str, dict[str, str]] = defaultdict(dict)
    conflicts: list[Conflict] = []
    for (group, environment), claimants in sorted(claims.items()):
        claimants.sort()
        groups[group][environment] = claimants[0][1]
        if len(claimants) > 1:
            conflicts.append(
                Conflict(group, environment, tuple(sorted(name for _, name in claimants)))
            )
    ordered = {
        group: {env: environments[env] for env in sorted(environments, key=_environment_order)}
        for group, environments in sorted(groups.items())
    }
    return Grouping(ordered, tuple(unmatched), tuple(system), tuple(conflicts), source_of)


def _environment_order(environment: str) -> tuple[int, str]:
    known = environment in ENVIRONMENTS
    return (ENVIRONMENTS.index(environment) if known else len(ENVIRONMENTS), environment)


@dataclass(frozen=True)
class Lifecycle:
    """One life of a namespace: the same name with another UID is another life."""

    cluster: str
    namespace: str
    uid: str
    opened_at: datetime
    closed_at: datetime | None = None


class GroupEventKind(StrEnum):
    OPENED = "opened"  # first environment of a group never seen before
    EXPANDED = "expanded"  # an environment the group did not have
    ENVIRONMENT_CLOSED = "environment_closed"
    ENVIRONMENT_REOPENED = "environment_reopened"
    CLOSED = "closed"  # last environment closed
    REOPENED = "reopened"  # a closed group comes back: not a new application


@dataclass(frozen=True)
class GroupEvent:
    cluster: str
    group: str
    environment: str
    namespace: str
    kind: GroupEventKind
    at: datetime


def group_events(grouping: Grouping, lifecycles: Iterable[Lifecycle]) -> list[GroupEvent]:
    """Events of every group of one cluster in time order. A close before an open at one moment."""
    member = grouping.membership()
    changes: list[tuple[datetime, int, Lifecycle]] = []
    for item in lifecycles:
        if item.namespace not in member:
            continue
        changes.append((item.opened_at, 1, item))
        if item.closed_at is not None:
            changes.append((item.closed_at, 0, item))
    changes.sort(key=lambda change: (change[0], change[1], change[2].namespace, change[2].uid))

    active: dict[str, set[tuple[str, str]]] = defaultdict(set)
    seen_environments: dict[str, set[str]] = defaultdict(set)
    ever_opened: set[str] = set()
    events: list[GroupEvent] = []
    for at, opening, item in changes:
        group, environment = member[item.namespace]
        life = (item.namespace, item.uid)
        if opening:
            if not active[group]:
                kind = GroupEventKind.REOPENED if group in ever_opened else GroupEventKind.OPENED
            elif environment in seen_environments[group]:
                kind = GroupEventKind.ENVIRONMENT_REOPENED
            else:
                kind = GroupEventKind.EXPANDED
            active[group].add(life)
            seen_environments[group].add(environment)
            ever_opened.add(group)
        else:
            active[group].discard(life)
            kind = GroupEventKind.ENVIRONMENT_CLOSED if active[group] else GroupEventKind.CLOSED
        events.append(GroupEvent(item.cluster, group, environment, item.namespace, kind, at))
    return events


def business_count(clusters: Mapping[str, Grouping], pairs: Mapping[str, str]) -> int:
    """Applications counted once across a verified pair of clusters; others never merge by name."""
    seen = {
        (pairs.get(cluster, f"cluster:{cluster}"), group)
        for cluster, grouping in clusters.items()
        for group in grouping.groups
    }
    return len(seen)
