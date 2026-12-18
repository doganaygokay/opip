"""When real data counts as out of date."""

from datetime import UTC, datetime, timedelta

from app.models import Cluster
from app.services.observations import _stale


def cluster(source_type: str = "local_folder") -> Cluster:
    return Cluster(source_type=source_type, import_interval_minutes=15)


def test_data_of_hourly_batches_is_not_stale_after_ninety_minutes() -> None:
    """A collector publishes a period of an hour only when it is over, so the newest value is
    up to about 1.5 hours old in normal operation."""
    now = datetime.now(UTC)
    hourly = timedelta(hours=1)
    assert _stale(cluster(), now - timedelta(minutes=90), 300, hourly) is False
    assert _stale(cluster(), now - timedelta(minutes=170), 300, hourly) is True
    # Without batches of known length, two imports or three observations.
    assert _stale(cluster(), now - timedelta(minutes=29), 300, None) is False
    assert _stale(cluster(), now - timedelta(minutes=31), 300, None) is True


def test_synthetic_data_is_never_stale() -> None:
    old = datetime(2020, 1, 1, tzinfo=UTC)
    assert _stale(cluster(source_type="synthetic"), old, 300, None) is None
    assert _stale(cluster(), None, 300, None) is None
