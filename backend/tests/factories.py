"""Builds contract-conforming batches, independent of the synthetic generator."""

import gzip
import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

START = datetime(2026, 6, 1, tzinfo=UTC)


def record(hour: int = 0, **overrides: Any) -> dict[str, Any]:
    return {
        "schema_version": "1.0",
        "cluster_id": "real-01",
        "timestamp": f"{START + timedelta(hours=hour):%Y-%m-%dT%H:%M:%SZ}",
        "metric_name": "cluster_cpu_request",
        "value": 100 + hour,
        "unit": "cores",
        "labels": {},
        "quality": "valid",
    } | overrides


def write_batch(
    folder: Path,
    batch_id: str,
    records: list[Any],
    *,
    level: str = "cluster",
    manifest: dict[str, Any] | None = None,
    file: dict[str, Any] | None = None,
) -> Path:
    """Write one batch with one file. Keyword dictionaries override manifest fields."""
    text = "".join((r if isinstance(r, str) else json.dumps(r)) + "\n" for r in records)
    data = gzip.compress(text.encode())
    relative = f"metrics/2026/06/01/{batch_id}.{level}.jsonl.gz"
    path = folder / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    entry = {
        "path": relative,
        "level": level,
        "sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data),
        "record_count": len(records),
        "interval_seconds": 3600,
        "period_start": START.isoformat(),
        "period_end": (START + timedelta(days=1)).isoformat(),
    } | (file or {})
    content = {
        "schema_version": "1.0",
        "batch_id": batch_id,
        "cluster_id": "real-01",
        "source": "ansible-awx",
        "collection_started_at": START.isoformat(),
        "collection_finished_at": START.isoformat(),
        "status": "complete",
        "record_count": entry["record_count"],
        "files": [entry],
    } | (manifest or {})
    target = folder / "manifests" / f"{batch_id}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(content))
    return target
