import gzip
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from app.ingestion.contract import ManifestFile
from app.ingestion.paths import PathError, normalize_folder_path, resolve_inside
from app.ingestion.reader import (
    MAX_LINE_BYTES,
    BatchRejectedError,
    InvalidRecordError,
    RecordParser,
    iter_lines,
    open_verified,
    parse_manifest,
    read_manifest,
)
from tests.factories import record, write_batch

ROOT = Path("/data/incoming")


@pytest.mark.parametrize("raw", ["nonprod", "/data/incoming/nonprod", " /data/incoming/nonprod/ "])
def test_folder_path_is_normalized(raw: str) -> None:
    assert normalize_folder_path(raw, ROOT) == "/data/incoming/nonprod"


@pytest.mark.parametrize(
    "raw",
    ["", "/", "/data/incoming", "/etc", "../etc", "/data/incoming/../../etc", "a/../../b",
     "/data/incoming-other/x", "a\0b", "C:\\OPIP\\data", "\\\\server\\share"],
)  # fmt: skip
def test_unsafe_folder_path_is_rejected(raw: str) -> None:
    with pytest.raises(PathError):
        normalize_folder_path(raw, ROOT)


def test_windows_path_explains_the_mount() -> None:
    with pytest.raises(PathError, match="OPIP_IMPORT_ROOT"):
        normalize_folder_path("C:\\OPIP\\cluster-data", ROOT)


def test_symlink_must_not_leave_the_root(tmp_path: Path) -> None:
    root, outside = tmp_path / "root", tmp_path / "outside"
    (root / "real").mkdir(parents=True)
    outside.mkdir()
    (root / "escape").symlink_to(outside)
    (root / "alias").symlink_to(root / "real")
    assert resolve_inside(root, root / "alias") == root / "real"
    with pytest.raises(PathError, match="outside"):
        resolve_inside(root, root / "escape")


def open_entry(manifest: Path, folder: Path, limit: int = 10**6) -> ManifestFile:
    entry = parse_manifest(read_manifest(manifest, folder)).files[0]
    open_verified(entry, folder, limit).close()
    return entry


def test_valid_file_is_accepted(tmp_path: Path) -> None:
    open_entry(write_batch(tmp_path, "b1", [record()]), tmp_path)


@pytest.mark.parametrize(
    ("file", "message"),
    [
        ({"sha256": "0" * 64}, "checksum"),
        ({"bytes": 1}, "size differs"),
        ({"path": "../secret.jsonl.gz"}, "unsafe path"),
        ({"path": "/etc/passwd"}, "unsafe path"),
        ({"path": "metrics/absent.jsonl.gz"}, "missing"),
        ({"path": "metrics/data.csv"}, "only .jsonl.gz"),
    ],
)
def test_bad_file_entry_is_rejected(tmp_path: Path, file: dict[str, Any], message: str) -> None:
    manifest = write_batch(tmp_path, "b1", [record()], file=file)
    with pytest.raises(BatchRejectedError, match=message):
        open_entry(manifest, tmp_path)


def test_data_file_symlink_outside_the_cluster_folder_is_rejected(tmp_path: Path) -> None:
    folder, other = tmp_path / "one", tmp_path / "two"
    manifest = write_batch(folder, "b1", [record()])
    write_batch(other, "b1", [record()])
    data = folder / "metrics/2026/06/01/b1.cluster.jsonl.gz"
    data.unlink()
    data.symlink_to(other / "metrics/2026/06/01/b1.cluster.jsonl.gz")
    with pytest.raises(BatchRejectedError, match="outside"):
        open_entry(manifest, folder)


def test_file_over_the_size_limit_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(BatchRejectedError, match="larger than"):
        open_entry(write_batch(tmp_path, "b1", [record()]), tmp_path, limit=10)


@pytest.mark.parametrize(
    "content",
    ["", "[]", "{", '{"schema_version": "1.0"}'],
)
def test_malformed_manifest_is_rejected(content: str) -> None:
    with pytest.raises(BatchRejectedError, match="Invalid manifest"):
        parse_manifest(content.encode())


def test_incomplete_or_unsupported_manifest_is_rejected(tmp_path: Path) -> None:
    running = write_batch(tmp_path, "b1", [record()], manifest={"status": "running"})
    future = write_batch(tmp_path, "b2", [record()], manifest={"schema_version": "2.0"})
    minor = write_batch(tmp_path, "b3", [record()], manifest={"schema_version": "1.9", "new": 1})
    with pytest.raises(BatchRejectedError, match="status"):
        parse_manifest(running.read_bytes())
    with pytest.raises(BatchRejectedError, match="Unsupported schema version"):
        parse_manifest(future.read_bytes())
    parse_manifest(minor.read_bytes())


def read_all(path: Path, limit: int) -> list[bytes]:
    with path.open("rb") as handle:
        return list(iter_lines(handle, "f", limit))


def test_decompression_is_bounded(tmp_path: Path) -> None:
    bomb = tmp_path / "bomb.gz"
    bomb.write_bytes(gzip.compress(b"x\n" * 1_000_000))
    with pytest.raises(BatchRejectedError, match="too large"):
        read_all(bomb, 1000)
    bomb.write_bytes(gzip.compress(b"x" * (MAX_LINE_BYTES * 10)))
    with pytest.raises(BatchRejectedError, match="longer than"):
        read_all(bomb, 10**9)


@pytest.mark.parametrize("damage", ["truncated", "not gzip"])
def test_damaged_gzip_is_rejected(tmp_path: Path, damage: str) -> None:
    path = tmp_path / "f.gz"
    data = gzip.compress(b"line\n" * 1000)
    path.write_bytes(data[: len(data) // 2] if damage == "truncated" else b"plain text")
    with pytest.raises(BatchRejectedError, match="damaged"):
        read_all(path, 10**6)


@pytest.fixture
def parser(tmp_path: Path) -> RecordParser:
    entry = parse_manifest(write_batch(tmp_path, "b", [record()]).read_bytes()).files[0]
    return RecordParser("real-01", entry, datetime(2026, 12, 1, tzinfo=UTC))


def to_line(value: Any) -> bytes:
    return json.dumps(value).encode()


def test_valid_record_is_parsed(parser: RecordParser) -> None:
    parsed = parser.parse(to_line(record(2, quality="suspect")))
    assert parsed.series == ("cluster_cpu_request", "", "", "", "", "", "")
    assert parsed.timestamp == datetime(2026, 6, 1, 2, tzinfo=UTC)
    assert (parsed.value, parsed.suspect) == (102.0, True)


@pytest.mark.parametrize(
    ("labels", "role"),
    [
        ({"node": "n1"}, "worker"),  # version 1.0 had worker nodes only
        ({"node": "n1", "node_role": "infra"}, "infra"),
        ({"node": "n1", "node_role": "control-plane"}, "control-plane"),
        ({"node": "n1", "node_role": "other"}, "other"),
    ],
)
def test_node_records_carry_their_role(tmp_path: Path, labels: dict[str, str], role: str) -> None:
    node = record(metric_name="node_ready", unit="count", value=1, labels=labels)
    entry = parse_manifest(write_batch(tmp_path, "b", [node], level="node").read_bytes()).files[0]
    parser = RecordParser("real-01", entry, datetime(2026, 12, 1, tzinfo=UTC))
    assert parser.parse(to_line(node)).series == ("node_ready", "n1", role, "", "", "", "")


def test_an_unknown_node_role_is_refused(tmp_path: Path) -> None:
    node = record(
        metric_name="node_ready", unit="count", value=1, labels={"node": "n1", "node_role": "gpu"}
    )
    entry = parse_manifest(write_batch(tmp_path, "b", [node], level="node").read_bytes()).files[0]
    parser = RecordParser("real-01", entry, datetime(2026, 12, 1, tzinfo=UTC))
    with pytest.raises(InvalidRecordError, match="node_role"):
        parser.parse(to_line(node))


@pytest.mark.parametrize(
    "override",
    [
        {"value": -1},
        {"value": None},
        {"value": "5"},
        {"value": True},
        {"value": float("nan")},
        {"value": float("inf")},
        {"value": 10**400},
        {"unit": "millicores"},
        {"metric_name": "unknown"},
        {"metric_name": ["list"]},
        {"metric_name": "node_cpu_usage"},
        {"cluster_id": "other"},
        {"schema_version": "2.0"},
        {"schema_version": 1},
        {"quality": "good"},
        {"labels": None},
        {"timestamp": "2026-06-01T00:00:00"},
        {"timestamp": "2026-06-01T00:00:00+03:00"},
        {"timestamp": "2026-13-01T00:00:00Z"},
        {"timestamp": "2026-06-02T00:00:00Z"},
        {"timestamp": 0},
    ],
    ids=str,
)
def test_invalid_record_is_refused(parser: RecordParser, override: dict[str, Any]) -> None:
    with pytest.raises(InvalidRecordError):
        parser.parse(to_line(record(**override)))


@pytest.mark.parametrize("line", [b"", b"{", b"[]", b"\xff\xfe", b"[" * 60_000])
def test_broken_json_is_refused(parser: RecordParser, line: bytes) -> None:
    with pytest.raises(InvalidRecordError):
        parser.parse(line)


@pytest.mark.parametrize(
    "labels", [{"node": value} for value in ("", 1, None, "a\0", "\ud800", "x" * 254)]
)
def test_required_labels_are_checked(tmp_path: Path, labels: dict[str, Any]) -> None:
    manifest = write_batch(tmp_path, "b", [record()], level="node")
    entry = parse_manifest(manifest.read_bytes()).files[0]
    parser = RecordParser("real-01", entry, datetime(2026, 12, 1, tzinfo=UTC))
    node = record(metric_name="node_cpu_usage", labels={"node": "n1", "ignored": "x"})
    assert parser.parse(to_line(node)).series[1] == "n1"
    with pytest.raises(InvalidRecordError, match="label node"):
        parser.parse(to_line(node | {"labels": labels}))
