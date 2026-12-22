"""What a role can allow. The interface shows these as check boxes, grouped as below."""

from enum import StrEnum


class Permission(StrEnum):
    CAPACITY_VIEW = "capacity.view"
    FORECASTS_VIEW = "forecasts.view"
    FORECASTS_RUN = "forecasts.run"
    MODELS_VIEW = "models.view"
    MODELS_RUN = "models.run"
    OPTIMIZATION_VIEW = "optimization.view"
    OPTIMIZATION_RUN = "optimization.run"
    GROWTH_VIEW = "growth.view"
    EVENTS_VIEW = "events.view"
    EVENTS_EDIT = "events.edit"
    DATA_VIEW = "data.view"
    DATA_IMPORT = "data.import"
    CLUSTERS_MANAGE = "clusters.manage"
    NETWORK_MANAGE = "network.manage"
    SYNTHETIC_MANAGE = "synthetic.manage"
    ACCESS_MANAGE = "access.manage"


# Area of the interface, then its permissions in order. Used by the role editor.
GROUPS: dict[str, list[Permission]] = {
    "capacity": [Permission.CAPACITY_VIEW],
    "forecasts": [Permission.FORECASTS_VIEW, Permission.FORECASTS_RUN],
    "models": [Permission.MODELS_VIEW, Permission.MODELS_RUN],
    "optimization": [Permission.OPTIMIZATION_VIEW, Permission.OPTIMIZATION_RUN],
    "growth": [Permission.GROWTH_VIEW],
    "events": [Permission.EVENTS_VIEW, Permission.EVENTS_EDIT],
    "data": [Permission.DATA_VIEW, Permission.DATA_IMPORT, Permission.CLUSTERS_MANAGE],
    "network": [Permission.NETWORK_MANAGE],
    "synthetic": [Permission.SYNTHETIC_MANAGE],
    "access": [Permission.ACCESS_MANAGE],
}

# A permission that changes something includes seeing it: running forecasts without seeing them
# makes no sense, and the interface could not show the result.
IMPLIES: dict[Permission, Permission] = {
    Permission.FORECASTS_RUN: Permission.FORECASTS_VIEW,
    Permission.MODELS_RUN: Permission.MODELS_VIEW,
    Permission.OPTIMIZATION_RUN: Permission.OPTIMIZATION_VIEW,
    Permission.EVENTS_EDIT: Permission.EVENTS_VIEW,
    Permission.DATA_IMPORT: Permission.DATA_VIEW,
    Permission.CLUSTERS_MANAGE: Permission.DATA_VIEW,
    Permission.NETWORK_MANAGE: Permission.CAPACITY_VIEW,
}

# Permissions a role limited to namespaces may have: they show the data of its namespaces only.
NAMESPACED = frozenset({Permission.OPTIMIZATION_VIEW, Permission.GROWTH_VIEW})

# Data that belongs to clusters as a whole. A role limited to some namespaces never gets these,
# because cluster totals would show what the other namespaces use.
CLUSTER_WIDE = frozenset(
    {
        Permission.CAPACITY_VIEW,
        Permission.FORECASTS_VIEW,
        Permission.FORECASTS_RUN,
        Permission.MODELS_VIEW,
        Permission.MODELS_RUN,
        Permission.OPTIMIZATION_RUN,
        Permission.EVENTS_VIEW,
        Permission.EVENTS_EDIT,
        Permission.DATA_VIEW,
        Permission.DATA_IMPORT,
        Permission.CLUSTERS_MANAGE,
        Permission.NETWORK_MANAGE,
        Permission.SYNTHETIC_MANAGE,
        Permission.ACCESS_MANAGE,
    }
)

# Not limited by a role's clusters: they concern OPIP itself, not the data of a cluster.
GLOBAL = frozenset({Permission.SYNTHETIC_MANAGE, Permission.ACCESS_MANAGE})


def with_implied(permissions: set[Permission]) -> set[Permission]:
    return permissions | {IMPLIES[item] for item in permissions if item in IMPLIES}
