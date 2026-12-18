"""Runs the playbook against Prometheus with the data of fixture.py (scripts/test-collector.ps1).

Collects, collects again (nothing new may appear), checks the queries, and leaves the published
folder and expected.json in /out for OPIP's own test of the importer.
"""

import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request

PROMETHEUS = "http://prometheus:9090"
# The inventory has the shape of the one in examples/: the cluster is the host, the module runs
# on opip_output_host. Here that is this container instead of a bastion.
INVENTORY = {
    "opip_clusters": {
        "hosts": {
            "nonprod-01": {
                "url": "https://api.nonprod-01.example.test:6443",
                "get_cluster_resources_sa": "not-checked-by-prometheus",
            },
        },
        "vars": {"opip_output_host": "localhost"},
    },
    "all": {"hosts": {"localhost": {"ansible_connection": "local",
                                    "ansible_python_interpreter": sys.executable}}},
}
VARIABLES = {
    # Prometheus stands in for Thanos, so the address derived from url is not used.
    "opip_thanos_url": PROMETHEUS,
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


def main():
    for _ in range(60):
        try:
            urllib.request.urlopen(PROMETHEUS + "/-/ready", timeout=2)
            break
        except OSError:
            time.sleep(1)
    else:
        sys.exit("Prometheus did not start")
    shutil.rmtree("/out/nonprod-01", ignore_errors=True)
    with open("/tmp/inventory.json", "w", encoding="utf-8") as stream:
        json.dump(INVENTORY, stream)

    first = playbook()
    batches = first["batches"]
    print("collect:", len(batches), "batches,", first["records"], "records, dropped", first["dropped"])
    assert len(batches) == 4, batches
    assert not any(first["dropped"].values()), first["dropped"]
    assert first["thanos_warnings"] == []
    assert first["folder"] == "/out/nonprod-01", first["folder"]

    again = playbook()
    print("again:", len(again["batches"]), "batches")
    assert again["batches"] == [] and not again["changed"]

    check = playbook(opip_mode="check", opip_until="2026-12-10T03:30:00Z")
    print("check: metrics without data:", check["without_data"])
    assert check["without_data"] == []
    assert check["metrics"]["cluster_workers_ready"]["total"] == 2
    assert check["metrics"]["cluster_cpu_request"]["total"] == 3.5  # 3.3 + the DeploymentConfig pod

    shutil.copy("/work/expected.json", "/out/expected.json")
    print("published folder and expected values are in /out")


if __name__ == "__main__":
    main()
