"""The collection module without Ansible, against a fake query API."""

import gzip
import json
import os
import re
import sys
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "roles/opip_collect/library"))
import opip_collect as collect  # noqa: E402

UTC = timezone.utc
QUERIES = yaml.safe_load((Path(__file__).resolve().parents[1] / "queries/openshift-4.yml").read_text())
NOW = datetime(2026, 12, 10, 6, 12, tzinfo=UTC)


class FakeThanos:
    """Answers every query with one series per label set given, or with the failures queued."""

    def __init__(self):
        self.failures = []
        self.namespaces = ["app"]
        # Answers 504 to queries for which this returns True.
        self.too_big = lambda query: False
        self.requests = []
        # The API server: creation times of namespaces, and statuses to answer first.
        self.created = {"app": "2026-01-01T00:00:00Z"}
        self.api_failures = []
        self.api_requests = []
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = "http://127.0.0.1:%d" % self.server.server_address[1]

    def _handler(self):
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                form = parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode())
                fake.requests.append((self.path, dict(self.headers), form))
                if fake.failures:
                    status, body = fake.failures.pop(0)
                    return self._send(status, body)
                if fake.too_big(form["query"][0]):
                    return self._send(504, {})
                return self._send(200, fake.answer(self.path, form))

            def do_GET(self):
                fake.api_requests.append((self.path, dict(self.headers)))
                if fake.api_failures:
                    return self._send(fake.api_failures.pop(0), {})
                name = self.path.rsplit("/", 1)[-1]
                if not self.path.startswith("/api/v1/namespaces/") or name not in fake.created:
                    return self._send(404, {"kind": "Status", "code": 404})
                return self._send(200, {"kind": "Namespace", "metadata": {
                    "name": name, "creationTimestamp": fake.created[name]}})

            def _send(self, status, body):
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        return Handler

    def answer(self, path, form):
        query = form["query"][0]
        labels = {"workload": "api", "workload_type": "deployment", "container": "api",
                  "node": "worker-0", "node_role": "worker"}
        if query.startswith("group by (namespace)"):
            return {"status": "success", "data": {"resultType": "vector", "result": [
                {"metric": {"namespace": name}, "value": [0, "1"]} for name in self.namespaces]}}
        found = re.search(r'namespace=~"([^"]*)"', query)
        names = found.group(1).split("|") if found else ["app"]
        if path.endswith("/query"):
            return {"status": "success", "data": {"resultType": "vector", "result": [
                {"metric": dict(labels, namespace=name), "value": [float(form["time"][0]), "2"]}
                for name in names]}}
        start, end, step = (float(form[key][0]) for key in ("start", "end", "step"))
        points = [[start + step * index, "1.5"] for index in range(int((end - start) // step) + 1)]
        return {"status": "success", "data": {"resultType": "matrix", "result": [
            {"metric": dict(labels, namespace=name), "values": points} for name in names]}}

    def close(self):
        self.server.shutdown()


@pytest.fixture
def thanos():
    fake = FakeThanos()
    yield fake
    fake.close()


@pytest.fixture
def params(thanos, tmp_path):
    return {
        "mode": "collect",
        "cluster_id": "nonprod-01",
        "thanos_url": thanos.url,
        "api_url": thanos.url,
        "namespace_include": "",
        "namespace_exclude": r"^(openshift|kube)(-.*)?$|^default$",
        "namespaces_per_query": 20,
        "token": "secret-token",
        "ca_file": None,
        "validate_certs": True,
        "output_root": str(tmp_path),
        "require_mount": False,
        "queries": QUERIES,
        "levels": ["cluster", "node", "workload"],
        "batch_minutes": 60,
        "lookback_days": 1,
        "since": "2026-12-10T03:00:00Z",
        "until": None,
        "delay_minutes": 10,
        "max_batches": 48,
        "timeout": 5,
        "retries": 3,
        "backoff_seconds": 1.0,
    }


def manifests(folder):
    return sorted((Path(folder) / "nonprod-01" / "manifests").glob("*.json"))


def test_publishes_one_complete_batch_per_missing_hour(params, thanos):
    result = collect.run(params, NOW)
    # 03:00 to 06:00; 06:00 to 07:00 is not over 10 minutes before now.
    assert [batch["period_start"] for batch in result["batches"]] == [
        "2026-12-10T05:00:00Z", "2026-12-10T03:00:00Z", "2026-12-10T04:00:00Z"]
    assert result["periods_left"] == 0
    folder = Path(params["output_root"]) / "nonprod-01"
    assert not list(folder.rglob("*.tmp")) and not (folder / ".opip-collect.lock").exists()
    manifest = json.loads(manifests(params["output_root"])[0].read_text())
    assert manifest["source"] == "ansible-awx" and manifest["dataset_id"] is None
    assert [entry["level"] for entry in manifest["files"]] == ["cluster", "node", "workload"]
    total = 0
    for entry in manifest["files"]:
        data = (folder / entry["path"]).read_bytes()
        assert collect.hashlib.sha256(data).hexdigest() == entry["sha256"]
        lines = gzip.decompress(data).decode().splitlines()
        assert len(lines) == entry["record_count"]
        total += len(lines)
        records = [json.loads(line) for line in lines]
        steps = {"cluster": 12, "node": 12, "workload": 4}[entry["level"]]
        assert len(records) == steps * sum(
            1 for spec in QUERIES["metrics"].values() if spec["level"] == entry["level"])
        assert records[0]["timestamp"] == entry["period_start"]
        assert records[-1]["timestamp"] < entry["period_end"]
    assert total == manifest["record_count"]
    workload = [json.loads(line) for line in gzip.decompress(
        (folder / manifest["files"][2]["path"]).read_bytes()).decode().splitlines()]
    assert workload[0]["labels"] == {
        "container": "api", "namespace": "app", "workload_kind": "Deployment", "workload_name": "api"}


def test_folders_are_readable_by_others_even_with_umask_077(params, thanos):
    """Become often runs with umask 077; the files must still be copyable to OPIP by another user."""
    folder = Path(params["output_root"]) / "nonprod-01"
    (folder / "metrics").mkdir(parents=True, mode=0o700)  # left by an earlier run
    old = os.umask(0o077)
    try:
        collect.run(params, NOW)
    finally:
        os.umask(old)
    folders = [folder, *[path for path in folder.rglob("*") if path.is_dir()]]
    assert len(folders) > 4
    assert {oct(path.stat().st_mode & 0o777) for path in folders} == {"0o755"}
    files = [path for path in folder.rglob("*") if path.is_file()]
    assert files and {oct(path.stat().st_mode & 0o777) for path in files} == {"0o644"}


def test_a_second_run_publishes_nothing_and_a_lost_batch_is_collected_again(params, thanos):
    collect.run(params, NOW)
    again = collect.run(params, NOW)
    assert again["batches"] == [] and again["changed"] is False
    lost = manifests(params["output_root"])[1]
    period = json.loads(lost.read_text())["files"][0]["period_start"]
    lost.unlink()
    repaired = collect.run(params, NOW)
    assert [batch["period_start"] for batch in repaired["batches"]] == [period]


def test_backfill_is_split_over_runs(params):
    params.update(since=None, lookback_days=2, max_batches=10)
    first = collect.run(params, NOW)
    assert len(first["batches"]) == 10 and first["periods_left"] == 38
    # The newest hour, then the oldest, which leave Prometheus first.
    assert first["batches"][0]["period_start"] == "2026-12-10T05:00:00Z"
    assert first["batches"][1]["period_start"] == "2026-12-08T06:00:00Z"
    assert collect.run(params, NOW)["periods_left"] == 28


def test_a_new_level_is_collected_for_old_periods(params):
    collect.run(dict(params, levels=["cluster"]), NOW)
    result = collect.run(params, NOW)
    assert len(result["batches"]) == 3
    levels = [[entry["level"] for entry in json.loads(path.read_text())["files"]]
              for path in manifests(params["output_root"])]
    assert sorted(map(tuple, levels)) == [("cluster",)] * 3 + [("node", "workload")] * 3


def test_retries_with_growing_pauses_then_succeeds(params, thanos):
    pauses = []
    thanos.failures = [(503, {"status": "error"}), (429, {}), (502, {})]
    result = collect.run(dict(params, since="2026-12-10T05:00:00Z"), NOW, sleep=pauses.append)
    assert len(result["batches"]) == 1
    assert len(pauses) == 3
    assert 1 <= pauses[0] < 1.3 and 2 <= pauses[1] < 2.6 and 4 <= pauses[2] < 5.1


def test_gives_up_after_the_retries_and_publishes_nothing_for_that_hour(params, thanos):
    thanos.failures = [(503, {})] * 10
    with pytest.raises(collect.CollectError, match="did not answer after 4 attempts"):
        collect.run(dict(params, since="2026-12-10T05:00:00Z"), NOW, sleep=lambda _: None)
    folder = Path(params["output_root"]) / "nonprod-01"
    assert manifests(params["output_root"]) == [] and not list(folder.rglob("*.gz"))
    assert not (folder / ".opip-collect.lock").exists()


def test_a_wrong_query_stops_at_once(params, thanos):
    thanos.failures = [(400, {"status": "error", "errorType": "bad_data", "error": "parse error"})]
    with pytest.raises(collect.CollectError, match="HTTP 400: parse error"):
        collect.run(params, NOW, sleep=lambda _: pytest.fail("no retry"))


def test_a_refused_token_names_the_role(params, thanos):
    thanos.failures = [(403, {})]
    with pytest.raises(collect.CollectError, match="cluster-monitoring-view"):
        collect.run(params, NOW, sleep=lambda _: pytest.fail("no retry"))


def test_sends_the_token_and_asks_thanos_for_complete_deduplicated_answers(params, thanos):
    collect.run(dict(params, since="2026-12-10T05:00:00Z", levels=["cluster"]), NOW)
    path, headers, form = thanos.requests[0]
    assert path == "/api/v1/query_range"
    assert headers["Authorization"] == "Bearer secret-token"
    assert form["dedup"] == ["true"] and form["partial_response"] == ["false"]
    assert form["step"] == ["300"]
    assert form["end"][0] == str(datetime(2026, 12, 10, 5, 55, tzinfo=UTC).timestamp())
    assert "{" + "workers}" not in form["query"][0] and "[300s]" in " ".join(
        f["query"][0] for _, _, f in thanos.requests)


def test_values_are_mapped_and_missing_ones_left_out():
    at = datetime(2026, 12, 10, 1, tzinfo=UTC).timestamp()
    counts = dict.fromkeys(("without_labels", "repeated_series", "not_finite", "negative"), 0)
    spec = {"unit": "cores"}
    labelmap = QUERIES["labels"]["container"]
    own = {"namespace": "a", "workload": "w", "workload_type": "statefulset", "container": "c"}
    result = [
        {"metric": own, "values": [[at, "0.123456"], [at + 300, "NaN"],
                                   [at + 600, "-1e-9"], [at + 900, "-2"]]},
        {"metric": own, "values": [[at, "9"]]},
        {"metric": dict(own, container=""), "values": [[at, "1"]]},
    ]
    lines = collect.to_records("c-1", "container_cpu_usage", spec, labelmap, result, counts)
    records = [json.loads(line) for line in lines]
    assert [record["value"] for record in records] == [0.1235, 0.0]
    assert records[0]["labels"]["workload_kind"] == "StatefulSet"
    assert records[0]["timestamp"] == "2026-12-10T01:00:00Z"
    assert counts == {"without_labels": 1, "repeated_series": 1, "not_finite": 1, "negative": 1}
    whole = collect.to_records("c-1", "container_restarts", {"unit": "count"}, labelmap,
                               [{"metric": own, "values": [[at, "1.034"]]}], counts)
    assert json.loads(whole[0])["value"] == 1


def test_refuses_a_folder_that_is_no_mount(params):
    with pytest.raises(collect.CollectError, match="not a mount point"):
        collect.run(dict(params, require_mount=True), NOW)
    with pytest.raises(collect.CollectError, match="does not exist"):
        collect.run(dict(params, output_root=params["output_root"] + "/missing"), NOW)
    with pytest.raises(collect.CollectError, match="lowercase"):
        collect.run(dict(params, cluster_id="../etc"), NOW)


def test_one_collection_per_cluster_at_a_time(params):
    folder = Path(params["output_root"]) / "nonprod-01"
    folder.mkdir()
    lock = folder / ".opip-collect.lock"
    lock.write_text("other 1")
    with pytest.raises(collect.CollectError, match="Another collection"):
        collect.run(params, NOW)
    old = (datetime.now() - timedelta(hours=7)).timestamp()
    os.utime(lock, (old, old))
    assert len(collect.run(params, NOW)["batches"]) == 3


def test_settings_are_checked():
    with pytest.raises(collect.CollectError, match="must divide"):
        collect.check_settings({"batch_minutes": 7, "max_batches": 1, "lookback_days": 1},
                               collect.Catalog(QUERIES, ["workload"]))
    broken = dict(QUERIES, metrics={"x": {"level": "cluster", "unit": "cores", "labels": "none",
                                          "query": "sum({nothing})"}})
    with pytest.raises(collect.CollectError, match="unknown placeholder"):
        collect.Catalog(broken, ["cluster"])
    off = dict(QUERIES["metrics"]["cluster_cpu_limit"], enabled=False)
    catalog = collect.Catalog(dict(QUERIES, metrics=dict(QUERIES["metrics"], cluster_cpu_limit=off)),
                              ["cluster"])
    assert "cluster_cpu_limit" not in catalog.metrics and "node_ready" not in catalog.metrics


def test_check_reports_every_metric_without_writing(params, tmp_path):
    result = collect.run(dict(params, mode="check", output_root=str(tmp_path / "none")), NOW)
    assert set(result["metrics"]) == set(QUERIES["metrics"])
    assert result["metrics"]["node_cpu_usage"] == {
        "series": 1, "total": 2.0, "lowest": 2.0, "highest": 2.0,
        "example": {"node": "worker-0", "node_role": "worker"}, "dropped": {}}
    assert result["without_data"] == [] and not (tmp_path / "none").exists()


def workload_namespaces(thanos):
    found = set()
    for _, _, form in thanos.requests:
        match = re.search(r'namespace=~"([^"]*)"', form["query"][0])
        if match:
            found.add(match.group(1))
    return found


def test_workloads_are_queried_for_groups_of_chosen_namespaces(params, thanos):
    thanos.namespaces = ["a-dev", "b-dev", "c-dev", "d-prod", "openshift-monitoring", "default", "BAD_"]
    collect.run(dict(params, since="2026-12-10T05:00:00Z", levels=["workload"],
                     namespace_include="-dev$", namespaces_per_query=2), NOW)
    assert workload_namespaces(thanos) == {"a-dev|b-dev", "c-dev"}
    thanos.requests.clear()
    collect.run(dict(params, since="2026-12-10T04:00:00Z", until="2026-12-10T05:00:00Z",
                     levels=["workload"]), NOW)
    assert workload_namespaces(thanos) == {"a-dev|b-dev|c-dev|d-prod"}


def test_a_group_that_times_out_is_split(params, thanos):
    thanos.namespaces = ["a", "b", "c", "d"]
    thanos.too_big = lambda query: re.search(r'namespace=~"[^"]*\|[^"]*\|', query) is not None
    pauses = []
    result = collect.run(dict(params, since="2026-12-10T05:00:00Z", levels=["workload"]), NOW,
                         sleep=pauses.append)
    workload = [spec for spec in QUERIES["metrics"].values() if spec["level"] == "workload"]
    assert result["split_queries"] == len(workload)  # once per workload metric
    assert workload_namespaces(thanos) >= {"a|b", "c|d"}
    folder = Path(params["output_root"]) / "nonprod-01"
    data = next(folder.rglob("*.workload.jsonl.gz")).read_bytes()
    names = {json.loads(line)["labels"]["namespace"] for line in gzip.decompress(data).splitlines()}
    assert names == {"a", "b", "c", "d"}


def test_one_namespace_that_times_out_stops_the_period(params, thanos):
    thanos.too_big = lambda query: 'namespace=~"' in query
    with pytest.raises(collect.CollectError, match="Period 2026-12-10T05:00:00Z.*HTTP 504"):
        collect.run(dict(params, since="2026-12-10T05:00:00Z", levels=["workload"]), NOW,
                    sleep=lambda _: None)
    assert manifests(params["output_root"]) == []


def test_without_namespaces_in_scope_workloads_are_empty(params, thanos):
    thanos.namespaces = ["openshift-etcd"]
    result = collect.run(dict(params, since="2026-12-10T05:00:00Z", levels=["workload"]), NOW)
    assert result["records"] == 0 and len(result["batches"]) == 1


def test_thanos_route_from_the_api_address():
    assert collect.thanos_url_of("https://api.nonprod-01.corp.local:6443") == (
        "https://thanos-querier-openshift-monitoring.apps.nonprod-01.corp.local")
    with pytest.raises(collect.CollectError, match="opip_thanos_url"):
        collect.thanos_url_of("https://10.0.0.1:6443")
    with pytest.raises(collect.CollectError, match="opip_thanos_url"):
        collect.thanos_url_of(None)


def published(folder, metric):
    found = []
    for path in sorted((Path(folder) / "nonprod-01" / "metrics").rglob("*.workload.jsonl.gz")):
        for line in gzip.decompress(path.read_bytes()).decode().splitlines():
            record = json.loads(line)
            if record["metric_name"] == metric:
                found.append(record)
    return sorted(found, key=lambda record: record["timestamp"])


def test_creation_times_come_from_the_api_from_the_moment_of_creation(params, thanos):
    # Created during the first hour: the two earlier moments belong to an older namespace of the name.
    thanos.created = {"app": "2026-12-10T03:30:00Z"}
    result = collect.run(dict(params, levels=["workload"]), NOW)
    assert len(result["batches"]) == 3
    created = published(params["output_root"], "namespace_created")
    assert [record["timestamp"][11:16] for record in created] == [
        "03:30", "03:45", "04:00", "04:15", "04:30", "04:45", "05:00", "05:15", "05:30", "05:45"]
    assert {record["value"] for record in created} == {1796873400}  # 2026-12-10T03:30:00Z
    assert {json.dumps(record["labels"]) for record in created} == {'{"namespace": "app"}'}
    # One GET for three batches, with the token; the answer is kept for the next runs.
    assert result["creation_times"] == {"known": 1, "api_requests": 1, "problem": None}
    path, headers = thanos.api_requests[0]
    assert path == "/api/v1/namespaces/app" and headers["Authorization"] == "Bearer secret-token"
    kept = json.loads((Path(params["output_root"]) / "nonprod-01" / ".namespaces.json").read_text())
    assert kept["namespaces"] == {"app": {"created": 1796873400, "checked": "2026-12-10T06:12:00Z"}}


def test_creation_times_are_asked_again_after_a_day(params, thanos):
    collect.run(dict(params, levels=["workload"]), NOW)
    later = collect.run(dict(params, levels=["workload"], since="2026-12-10T01:00:00Z",
                             until="2026-12-10T03:00:00Z"),
                        NOW + timedelta(hours=23))
    assert later["creation_times"]["api_requests"] == 0 and len(later["batches"]) == 2
    # Deleted and created again under the same name.
    thanos.created = {"app": "2026-12-11T05:00:00Z"}
    next_day = collect.run(dict(params, levels=["workload"], since="2026-12-11T05:00:00Z"),
                           NOW + timedelta(days=1))
    assert next_day["creation_times"] == {"known": 1, "api_requests": 1, "problem": None}
    assert published(params["output_root"], "namespace_created")[-1]["value"] == 1796965200


def test_a_deleted_namespace_has_no_creation_time_and_the_rest_is_collected(params, thanos):
    thanos.namespaces = ["app", "gone"]
    result = collect.run(dict(params, since="2026-12-10T05:00:00Z", levels=["workload"]), NOW)
    assert result["dropped"]["without_created"] == 1
    assert {record["labels"]["namespace"] for record in published(params["output_root"], "namespace_created")} == {"app"}
    assert {record["labels"]["namespace"] for record in published(params["output_root"], "workload_replicas")} == {"app", "gone"}
    assert result["creation_times"]["problem"] is None


@pytest.mark.parametrize(
    "change, problem",
    [
        ({"failures": [403]}, "needs get on namespaces"),
        ({"api_url": None}, "api_url is not set"),
        ({"failures": [503, 503, 503, 503]}, "did not answer after 4 attempts"),
    ],
)
def test_without_answers_from_the_api_server_collection_goes_on(params, thanos, change, problem):
    thanos.namespaces = ["app", "other"]
    thanos.api_failures = list(change.get("failures", []))
    settings = dict(params, levels=["workload"], backoff_seconds=0.0)
    if "api_url" in change:
        settings["api_url"] = None
    result = collect.run(settings, NOW)
    assert len(result["batches"]) == 3
    assert problem in result["creation_times"]["problem"]
    # Asked until the first problem, then no more in this run.
    assert result["creation_times"]["api_requests"] == len(change.get("failures", []))
    assert published(params["output_root"], "namespace_created") == []
    assert len(published(params["output_root"], "workload_replicas")) == 3 * 4 * 2


def test_an_unknown_value_source_is_refused():
    queries = json.loads(json.dumps(QUERIES))
    queries["metrics"]["namespace_created"]["from_api"] = "labels"
    with pytest.raises(collect.CollectError, match="unknown from_api"):
        collect.Catalog(queries, ["workload"])
