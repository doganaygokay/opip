"""Application groups from namespace names, and their life cycles."""

from datetime import UTC, datetime, timedelta

from app.analytics.growth.grouping import (
    GroupEventKind,
    Lifecycle,
    ManualMapping,
    business_count,
    classify,
    group_events,
)

T0 = datetime(2026, 10, 1, tzinfo=UTC)


def day(value: float) -> datetime:
    return T0 + timedelta(days=value)


def test_four_environments_are_one_group_and_two_are_one_too() -> None:
    names = [
        "payment-api-dev",
        "payment-api-test",
        "payment-api-uat",
        "payment-api-preprod",
        "ledger-dev",
        "ledger-uat",
    ]
    grouping = classify(names)
    assert grouping.groups == {
        "ledger": {"dev": "ledger-dev", "uat": "ledger-uat"},
        "payment-api": {
            "dev": "payment-api-dev",
            "test": "payment-api-test",
            "uat": "payment-api-uat",
            "preprod": "payment-api-preprod",
        },
    }
    assert grouping.unmatched == ()


def test_only_the_last_suffix_is_removed() -> None:
    grouping = classify(["my-dev-api-test", "dev", "api-development", "api-dev-x"])
    assert grouping.groups == {"my-dev-api": {"test": "my-dev-api-test"}}
    assert grouping.unmatched == ("api-dev-x", "api-development", "dev")


def test_system_namespaces_stay_out_and_are_listed_apart() -> None:
    grouping = classify(["openshift-monitoring", "kube-system", "default", "web-dev"])
    assert set(grouping.groups) == {"web"}
    assert grouping.system == ("default", "kube-system", "openshift-monitoring")


def test_a_manual_mapping_wins_then_an_application_id_then_the_suffix() -> None:
    grouping = classify(
        ["pay-dev", "payment-api-test", "billing-x"],
        manual=[ManualMapping("pay-dev", "payment-api", "dev")],
        app_ids={"billing-x": ("billing", "uat"), "payment-api-test": ("other", "test")},
    )
    assert grouping.groups == {
        "billing": {"uat": "billing-x"},
        "payment-api": {"dev": "pay-dev"},
        "other": {"test": "payment-api-test"},
    }
    assert grouping.source_of["pay-dev"] == "manual"
    assert grouping.source_of["billing-x"] == "app_id"


def test_two_namespaces_for_one_environment_are_a_conflict() -> None:
    grouping = classify(
        ["payment-api-dev", "pay-dev"], manual=[ManualMapping("pay-dev", "payment-api", "dev")]
    )
    assert grouping.groups == {"payment-api": {"dev": "pay-dev"}}
    assert [(item.group, item.environment) for item in grouping.conflicts] == [
        ("payment-api", "dev")
    ]
    assert grouping.conflicts[0].namespaces == ("pay-dev", "payment-api-dev")


def lifecycle(name: str, opened: float, closed: float | None = None, uid: str = "") -> Lifecycle:
    return Lifecycle(
        cluster="a",
        namespace=name,
        uid=uid or name,
        opened_at=day(opened),
        closed_at=None if closed is None else day(closed),
    )


def kinds(events: list) -> list[tuple[str, str, float]]:  # type: ignore[type-arg]
    return [(item.kind.value, item.environment, (item.at - T0).days) for item in events]


def test_a_later_environment_is_an_expansion_not_a_new_group() -> None:
    grouping = classify(["payment-api-dev", "payment-api-test", "payment-api-uat"])
    events = group_events(
        grouping,
        [
            lifecycle("payment-api-dev", 0),
            lifecycle("payment-api-test", 3),
            lifecycle("payment-api-uat", 40),
        ],
    )
    assert kinds(events) == [("opened", "dev", 0), ("expanded", "test", 3), ("expanded", "uat", 40)]
    assert sum(item.kind is GroupEventKind.OPENED for item in events) == 1


def test_the_same_name_with_another_uid_is_a_new_life_cycle() -> None:
    grouping = classify(["web-dev", "web-test"])
    events = group_events(
        grouping,
        [
            lifecycle("web-dev", 0, 10, uid="a"),
            lifecycle("web-test", 2),
            # Deleted and created again while the group lives: the environment comes back.
            lifecycle("web-dev", 12, uid="b"),
        ],
    )
    assert kinds(events) == [
        ("opened", "dev", 0),
        ("expanded", "test", 2),
        ("environment_closed", "dev", 10),
        ("environment_reopened", "dev", 12),
    ]


def test_a_group_closes_with_its_last_environment_and_reopening_is_not_new() -> None:
    grouping = classify(["web-dev", "web-test"])
    events = group_events(
        grouping,
        [
            lifecycle("web-dev", 0, 5, uid="a"),
            lifecycle("web-test", 1, 8, uid="b"),
            lifecycle("web-dev", 20, uid="c"),
        ],
    )
    assert kinds(events) == [
        ("opened", "dev", 0),
        ("expanded", "test", 1),
        ("environment_closed", "dev", 5),
        ("closed", "test", 8),
        ("reopened", "dev", 20),
    ]
    assert sum(item.kind is GroupEventKind.OPENED for item in events) == 1


def test_a_paired_application_counts_once_and_independent_clusters_never_merge() -> None:
    clusters = {
        "a": classify(["web-dev"]),
        "b": classify(["web-dev", "web-test"]),
        "c": classify(["web-dev"]),
    }
    # a and b are an active-active pair; c stands alone.
    assert business_count(clusters, pairs={"a": "pair-1", "b": "pair-1"}) == 2
    assert business_count(clusters, pairs={}) == 3
