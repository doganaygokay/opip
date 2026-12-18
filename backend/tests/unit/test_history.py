from datetime import UTC, datetime, timedelta

import pytest

from app.services.history import BUCKETS, _axis, choose_bucket, csv_text

HOUR = 3600


@pytest.mark.parametrize(
    ("period", "interval", "expected"),
    [
        (timedelta(days=1), 900, 900),  # 96 points: every measurement
        (timedelta(days=7), 900, 1800),  # 672 measurements do not fit in 600 points
        (timedelta(days=30), 900, 3 * HOUR),
        (timedelta(days=365), 900, 24 * HOUR),
        (timedelta(days=365), 7 * HOUR, 24 * HOUR),
        (timedelta(days=100_000), 60, BUCKETS[-1]),
    ],
)
def test_bucket_is_the_finest_that_fits(period: timedelta, interval: int, expected: int) -> None:
    assert choose_bucket(period, interval, 600) == expected


def test_axis_starts_with_the_bucket_that_contains_the_start() -> None:
    start = datetime(2026, 6, 1, 1, 30, tzinfo=UTC)
    assert _axis(start, start + timedelta(hours=1), HOUR) == [
        datetime(2026, 6, 1, 1, tzinfo=UTC),
        datetime(2026, 6, 1, 2, tzinfo=UTC),
    ]


@pytest.mark.parametrize("text", ["=1+1", "+1", "-1", "@x"])
def testcsv_text_cannot_become_a_formula(text: str) -> None:
    assert csv_text(text) == f"'{text}"
    assert csv_text("worker-01") == "worker-01"
