"""Load test against the separate stack of compose.load.yaml. See scripts/load-test.ps1.

Creates synthetic datasets, then reads every page like several users do, and prints a report. Only
the standard library is used. It refuses any address that does not belong to the load stack.
"""

import argparse
import json
import random
import statistics
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

ALLOWED = ("http://backend:8000", "http://127.0.0.1:18000")
DATASETS: dict[str, dict[str, Any]] = {
    # Ten clusters, two months.
    "fleet": {"scenario": "slow_growth", "days": 60, "clusters": 10},
    # The longest history.
    "year": {"scenario": "rapid_growth", "days": 365, "clusters": 2},
    # The largest cluster that fits the limit of one dataset.
    "large": {
        "scenario": "stable",
        "days": 28,
        "clusters": 1,
        "deployments": 500,
        "nodes": 100,
        "pods": 10_000,
    },
    # Gaps, duplicates and invalid lines.
    "broken": {
        "scenario": "data_quality_problems",
        "days": 28,
        "clusters": 2,
        "faults": {"missing_pct": 8, "duplicate_pct": 3, "invalid_pct": 2},
    },
    "short": {"scenario": "stable", "days": 14, "clusters": 1},
}


class RequestFailedError(Exception):
    pass


@dataclass
class Api:
    base: str

    def call(self, method: str, path: str, body: Any = None) -> Any:
        request = urllib.request.Request(  # noqa: S310 - only ALLOWED addresses
            f"{self.base}/api/v1{path}",
            method=method,
            data=None if body is None else json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310
                content = response.read()
        except urllib.error.HTTPError as error:
            raise RequestFailedError(
                f"{method} {path}: {error.code} {error.read()[:300]!r}"
            ) from None
        except OSError as error:
            raise RequestFailedError(f"{method} {path}: {error}") from None
        is_json = "json" in (response.headers["Content-Type"] or "")
        return json.loads(content) if content and is_json else content

    def wait(self, job: dict[str, Any]) -> tuple[dict[str, Any], float]:
        """The finished job and the seconds from its start to its end, without waiting time."""
        started = time.monotonic()
        while job["status"] in ("queued", "running"):
            time.sleep(1)
            try:
                job = self.call("GET", f"/jobs/{job['id']}")
            except RequestFailedError as error:
                print(f"  {error}", flush=True)  # expected while a service is restarted on purpose
        return job, time.monotonic() - started


def generate(api: Api, name: str) -> dict[str, Any]:
    spec = DATASETS[name]
    clusters = [f"load-{name}-{number + 1:02d}" for number in range(spec["clusters"])]
    size = {
        "worker_nodes": spec.get("nodes", 8),
        "pods": spec.get("pods", 1500),
    }
    if "nodes" in spec:
        size |= {"cpu_request": spec["nodes"] * 35, "memory_request_gib": spec["nodes"] * 120}
    created = api.call(
        "POST",
        "/synthetic/generate",
        {
            "name": f"Load {name}",
            "scenario": spec["scenario"],
            "days": spec["days"],
            "seed": 7,
            "deployments": spec.get("deployments", 30),
            "clusters": [{"cluster_id": slug, **size} for slug in clusters],
            **spec.get("faults", {}),
        },
    )
    job: dict[str, Any] = created["job"]
    return job


@dataclass
class Measured:
    """Seconds per kind of request, shared by all simulated users."""

    times: dict[str, list[float]] = field(default_factory=lambda: defaultdict(list))
    errors: list[str] = field(default_factory=list)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def add(self, kind: str, seconds: float, error: str | None) -> None:
        with self.lock:
            self.times[kind].append(seconds)
            if error:
                self.errors.append(error)

    def report(self) -> None:
        print(f"{'request':26}{'count':>7}{'median':>9}{'P95':>9}{'highest':>9}  (seconds)")
        for kind, values in sorted(self.times.items()):
            ordered = sorted(values)
            p95 = ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))]
            print(
                f"{kind:26}{len(values):7}{statistics.median(values):9.3f}"
                f"{p95:9.3f}{ordered[-1]:9.3f}"
            )
        total = sum(map(len, self.times.values()))
        print(f"{total} requests, {len(self.errors)} errors")
        for error in self.errors[:10]:
            print("  ", error)


CAPACITY = "metric=cluster_cpu_request/cluster_cpu_allocatable"


def pages(clusters: list[str], rng: random.Random) -> list[tuple[str, str]]:
    """The requests behind the pages, for one cluster and for several."""
    one = rng.choice(clusters)
    chosen = rng.sample(clusters, min(6, len(clusters)))
    some = "&".join(f"cluster_id={slug}" for slug in chosen)
    single = f"cluster_id={one}"
    return [
        ("clusters", "/clusters?limit=200"),
        ("newest values", "/metrics/summary"),
        ("nodes", f"/clusters/{one}/nodes"),
        ("history, 7 days", f"/metrics/history?{single}&{CAPACITY}&days=7"),
        ("history, all", f"/metrics/history?{single}&{CAPACITY}"),
        (
            "history of a node",
            f"/metrics/history?{single}&metric=node_cpu_usage&node={one}-worker-01",
        ),
        ("history, 6 clusters", f"/metrics/history?{some}&{CAPACITY}"),
        ("import history", f"/imports?{single}"),
        ("data quality", "/data-quality"),
        ("jobs", "/jobs"),
        ("recommendations", "/optimization/recommendations?kind=synthetic"),
        ("recommendation totals", "/optimization/summary?kind=synthetic"),
        ("forecasts", "/forecasts"),
        ("unusual days", f"/events/suggestions?{single}"),
    ]


def browse(api: Api, clusters: list[str], users: int, seconds: float, think: float) -> Measured:
    measured = Measured()
    end = time.monotonic() + seconds

    def user(seed: int) -> None:
        rng = random.Random(seed)  # noqa: S311 - not for security
        while time.monotonic() < end:
            for kind, path in pages(clusters, rng):
                started, error = time.monotonic(), None
                try:
                    api.call("GET", path)
                except RequestFailedError as problem:
                    error = str(problem)
                measured.add(kind, time.monotonic() - started, error)
                time.sleep(rng.uniform(0, 2 * think))

    threads = [threading.Thread(target=user, args=(number,)) for number in range(users)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return measured


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=["generate", "browse"])
    parser.add_argument("--base", default=ALLOWED[0], choices=ALLOWED)
    parser.add_argument("--datasets", nargs="*", default=list(DATASETS), choices=list(DATASETS))
    parser.add_argument("--users", type=int, default=10)
    parser.add_argument("--seconds", type=float, default=60)
    parser.add_argument("--think", type=float, default=0.5, help="average pause between requests")
    options = parser.parse_args()
    api = Api(options.base)
    if options.step == "generate":
        failed = False
        for name in options.datasets:
            job, seconds = api.wait(generate(api, name))
            result = job["result"] or {}
            records = result.get("records_written", 0)
            print(
                f"{name:8} {job['status']:10} {seconds:7.0f} s {records:12,} records"
                f" {records / max(seconds, 1):8,.0f}/s  {job['error'] or ''}",
                flush=True,
            )
            failed |= job["status"] != "completed"
        return int(failed)
    clusters = [
        item["cluster_id"]
        for item in api.call("GET", "/clusters?limit=200")["items"]
        if item["active_dataset"]
    ]
    if not clusters:
        print("No cluster has data yet. Run the step generate first.")
        return 1
    measured = browse(api, clusters, options.users, options.seconds, options.think)
    measured.report()
    return int(bool(measured.errors))


if __name__ == "__main__":
    sys.exit(main())
