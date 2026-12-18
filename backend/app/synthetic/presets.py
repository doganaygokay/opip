"""Ready-made scenarios. Values are examples for synthetic data, not facts about real clusters."""

from typing import Any

from pydantic import BaseModel

from app.synthetic.params import ClusterParams, Scenario, SyntheticParams


class Preset(BaseModel):
    scenario: Scenario
    title: str
    description: str
    params: SyntheticParams


def _clusters(**overrides: Any) -> list[ClusterParams]:
    first = ClusterParams(cluster_id="nonprod-01")
    second = ClusterParams(
        cluster_id="nonprod-02",
        cpu_request=290,
        memory_request_gib=980,
        pods=1550,
        namespaces=185,
        cpu_growth_per_day=1.4,
    )
    return [cluster.model_copy(update=overrides) for cluster in (first, second)]


_NO_GROWTH = {"cpu_growth_per_day": 0, "memory_growth_gib_per_day": 0, "pod_growth_per_day": 0}

_DEFINITIONS: list[tuple[Scenario, str, str, dict[str, Any]]] = [
    (
        Scenario.STABLE,
        "Stable cluster",
        "Demand varies through the day and week but does not grow.",
        {"clusters": _clusters(**_NO_GROWTH), "events_per_month": 0},
    ),
    (
        Scenario.SLOW_GROWTH,
        "Slowly growing cluster",
        "A small, steady increase in requests.",
        {"clusters": _clusters()},
    ),
    (
        Scenario.RAPID_GROWTH,
        "Rapidly growing cluster",
        "Growth that reaches capacity within weeks.",
        {
            "clusters": _clusters(
                cpu_growth_per_day=5, memory_growth_gib_per_day=18, pod_growth_per_day=12
            )
        },
    ),
    (
        Scenario.HIGHLY_SEASONAL,
        "Highly seasonal cluster",
        "Strong daily and weekly cycles.",
        {"clusters": _clusters(), "daily_seasonality": 0.95, "weekly_seasonality": 0.8},
    ),
    (
        Scenario.TEMPORARY_PEAKS,
        "Temporary business peaks",
        "Three short periods of higher demand that should not count as growth.",
        {"clusters": _clusters(), "peaks_per_month": 6, "events_per_month": 0},
    ),
    (
        Scenario.PERMANENT_MIGRATION,
        "Permanent migration impact",
        "A lasting 20% step in demand after 60% of the history.",
        {"clusters": _clusters(), "events_per_month": 0},
    ),
    (
        Scenario.ACTIVE_ACTIVE_IMBALANCE,
        "Active-active imbalance",
        "Two paired clusters that receive 70% and 30% of the traffic.",
        {"clusters": _clusters()},
    ),
    (
        Scenario.OVER_PROVISIONED,
        "Over-provisioned cluster",
        "Requests about four times the actual usage.",
        {"clusters": _clusters(), "over_allocation_pct": 300, "under_provisioned_pct": 0},
    ),
    (
        Scenario.UNDER_PROVISIONED,
        "Under-provisioned cluster",
        "Half of the detailed workloads use more than they request.",
        {"clusters": _clusters(), "over_allocation_pct": 15, "under_provisioned_pct": 50},
    ),
    (
        Scenario.DATA_QUALITY_PROBLEMS,
        "Data quality problems",
        "Gaps, duplicates, invalid values and one batch with a missing file.",
        {"clusters": _clusters(), "missing_pct": 8, "duplicate_pct": 3, "invalid_pct": 2},
    ),
]


def presets() -> list[Preset]:
    result = []
    for scenario, title, description, values in _DEFINITIONS:
        params = SyntheticParams(name=title, scenario=scenario, **values)
        if scenario is Scenario.ACTIVE_ACTIVE_IMBALANCE:
            params.clusters[0].traffic_weight = 1.4
            params.clusters[1].traffic_weight = 0.6
        result.append(
            Preset(scenario=scenario, title=title, description=description, params=params)
        )
    return result
