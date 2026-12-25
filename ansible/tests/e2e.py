"""Runs the playbook against Prometheus with the data of fixture.py (scripts/test-collector.ps1).

Collects, collects again (nothing new may appear), checks the queries, runs one job for two
clusters at once, and leaves the published folder of the first and expected.json in /out for OPIP's
own test of the importer.
"""

import glob
import gzip
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from fixture import CREATED, EXCLUDED

PROMETHEUS = "http://prometheus:9090"
# The same Prometheus under a second name, so the two clusters have different addresses.
PROMETHEUS_02 = "http://prometheus-02:9090"
# The API server, for namespace creation times only.
API = "http://127.0.0.1:8001"
# The inventory has the shape of the one in examples/: the cluster is the host, the module runs
# on opip_output_host. Here that is this container instead of a bastion.
INVENTORY = {
    "opip_clusters": {
        "hosts": {
            # Prometheus stands in for Thanos, so the address derived from url is not used.
            "nonprod-01": {
                "url": API,
                "get_cluster_resources_sa": "not-checked-by-prometheus",
                "opip_thanos_url": PROMETHEUS,
            },
            "nonprod-02": {
                "url": API,
                "get_cluster_resources_sa": "not-checked-by-prometheus",
                "opip_thanos_url": PROMETHEUS_02,
            },
        },
        "vars": {"opip_output_host": "localhost"},
    },
    "all": {"hosts": {"localhost": {"ansible_connection": "local",
                                    "ansible_python_interpreter": sys.executable}}},
}
VARIABLES = {
    "opip_clusters": "nonprod-01",
    "opip_output_root": "/out",
    "opip_namespaces_per_query": 2,
    "opip_since": "2026-12-10T01:00:00Z",
    "opip_until": "2026-12-10T05:00:00Z",
}


def playbook(**extra):
    variables = dict(VARIABLES, **extra)
    here = os.path.dirname(os.path.abspath(__file__))
    environment = dict(
        os.environ,
        HOME="/tmp",
        OPIP_RESULT_FILE="/tmp/result.json",
        ANSIBLE_CALLBACK_PLUGINS=os.path.join(here, "callbacks"),
        ANSIBLE_CALLBACKS_ENABLED="opip_result",
        ANSIBLE_LOCALHOST_WARNING="false",
        ANSIBLE_INVENTORY_UNPARSED_WARNING="false",
        PYTHONWARNINGS="ignore",
    )
    run = subprocess.run(
        ["ansible-playbook", "-i", "/tmp/inventory.json", "collect.yml", "-e", json.dumps(variables)],
        capture_output=True, text=True, env=environment,
    )
    if run.returncode or not os.path.exists("/tmp/result.json"):
        sys.exit("ansible-playbook failed:\n" + run.stdout[-4000:] + run.stderr[-2000:])
    print(run.stdout.strip().splitlines()[-1])
    with open("/tmp/result.json", encoding="utf-8") as stream:
        result = json.load(stream)
    os.unlink("/tmp/result.json")
    return result


class FakeApi(BaseHTTPRequestHandler):
    """GET /api/v1/namespaces/<name> of the API server, with the creation times of fixture.py."""

    requests = []

    def log_message(self, *args):
        pass

    def do_GET(self):
        FakeApi.requests.append(self.path)
        name = self.path.rsplit("/", 1)[-1]
        if not self.path.startswith("/api/v1/namespaces/") or name not in CREATED:
            self.send_response(404)
            self.end_headers()
            return
        created = CREATED[name].strftime("%Y-%m-%dT%H:%M:%SZ")
        body = json.dumps({"kind": "Namespace", "metadata": {"name": name, "creationTimestamp": created}})
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body.encode())


def records(folder):
    """cluster_id of every record in the published files of folder."""
    found = set()
    for path in glob.glob(os.path.join(folder, "metrics", "**", "*.jsonl.gz"), recursive=True):
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            found.update(json.loads(line)["cluster_id"] for line in stream)
    return found


def main():
    for _ in range(60):
        try:
            urllib.request.urlopen(PROMETHEUS + "/-/ready", timeout=2)
            break
        except OSError:
            time.sleep(1)
    else:
        sys.exit("Prometheus did not start")
    server = ThreadingHTTPServer(("127.0.0.1", 8001), FakeApi)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    shutil.rmtree("/out/nonprod-01", ignore_errors=True)
    with open("/tmp/inventory.json", "w", encoding="utf-8") as stream:
        json.dump(INVENTORY, stream)

    first = playbook()["nonprod-01"]
    batches = first["batches"]
    print("collect:", len(batches), "batches,", first["records"], "records, dropped", first["dropped"])
    assert len(batches) == 4, batches
    assert not any(first["dropped"].values()), first["dropped"]
    assert first["thanos_warnings"] == []
    assert first["folder"] == "/out/nonprod-01", first["folder"]
    collected = sorted(name for name in CREATED if not EXCLUDED.search(name))
    print("creation times:", first["creation_times"])
    assert first["creation_times"] == {"known": len(collected), "api_requests": len(collected), "problem": None}
    assert sorted(path.rsplit("/", 1)[-1] for path in FakeApi.requests) == collected

    again = playbook()["nonprod-01"]
    print("again:", len(again["batches"]), "batches")
    assert again["batches"] == [] and not again["changed"]
    # Kept in .namespaces.json: within a day nothing is asked again.
    assert again["creation_times"]["api_requests"] == 0
    os.remove("/out/nonprod-01/.namespaces.json")  # OPIP's sample holds published files only

    check = playbook(opip_mode="check", opip_until="2026-12-10T03:30:00Z")["nonprod-01"]
    print("check: metrics without data:", check["without_data"])
    assert check["without_data"] == []
    assert check["metrics"]["cluster_workers_ready"]["total"] == 2
    assert check["metrics"]["cluster_cpu_request"]["total"] == 3.5  # 3.3 + the DeploymentConfig pod
    assert check["metrics"]["namespace_created"]["lowest"] == int(CREATED[collected[0]].timestamp())

    # One job for two clusters, as with opip_clusters: a,b in AWX: each cluster uses its own host
    # variables, gets its own folder and lock, and the two run at the same time.
    os.makedirs("/out/two", exist_ok=True)  # inside the mounted /out, as /mnt/opip on the bastion
    both = playbook(opip_clusters="nonprod-01,nonprod-02", opip_output_root="/out/two")
    print("two clusters:", {host: (len(r["batches"]), r["records"]) for host, r in sorted(both.items())})
    assert sorted(both) == ["nonprod-01", "nonprod-02"], sorted(both)
    for host, address in (("nonprod-01", PROMETHEUS), ("nonprod-02", PROMETHEUS_02)):
        result = both[host]
        assert result["folder"] == "/out/two/" + host, result["folder"]
        assert result["thanos_url"] == address, result["thanos_url"]
        assert len(result["batches"]) == 4 and result["records"] == first["records"], result
        assert not any(result["dropped"].values()), result["dropped"]
        assert records(result["folder"]) == {host}, records(result["folder"])
    shutil.rmtree("/out/two")
    server.shutdown()

    shutil.copy("/work/expected.json", "/out/expected.json")
    print("published folder and expected values are in /out")


if __name__ == "__main__":
    main()
