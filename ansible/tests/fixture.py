"""A small OpenShift cluster as Prometheus would store it, and what OPIP must make of it.

Writes OpenMetrics for promtool (raw metrics of kube-state-metrics, cAdvisor and the scheduler, plus
the owner recording rule) and expected.json with the value of every OPIP metric, calculated here by
hand from the same description. Nothing here knows the queries.

    python fixture.py <folder>
"""

import json
import re
import sys
from datetime import datetime, timedelta, timezone

UTC = timezone.utc
START = datetime(2026, 12, 10, 0, 0, tzinfo=UTC)
END = datetime(2026, 12, 10, 6, 0, tzinfo=UTC)
SCRAPE = 30
# The collector is run for this period (ansible/tests/run.sh).
COLLECT = (datetime(2026, 12, 10, 1, 0, tzinfo=UTC), datetime(2026, 12, 10, 5, 0, tzinfo=UTC))
MI, GI = 2**20, 2**30
NOT_READY = (datetime(2026, 12, 10, 3, 0, tzinfo=UTC), datetime(2026, 12, 10, 4, 0, tzinfo=UTC))
OOM_AT = datetime(2026, 12, 10, 2, 20, tzinfo=UTC)

NODES = {
    "master-0": ["master", "control-plane"],
    "master-1": ["master", "control-plane"],
    "master-2": ["master", "control-plane"],
    "infra-0": ["worker", "infra"],
    "infra-1": ["worker", "infra"],
    "worker-0": ["worker"],
    "worker-1": ["worker"],
    "worker-2": ["worker"],
    "edge-0": [],  # no role label at all
    "storage-0": ["worker", "storage"],  # another role besides worker: not a worker
}
WORKERS = ["worker-0", "worker-1", "worker-2"]
# The role OPIP gives every node: the first that applies of control-plane, infra, worker (the worker
# role alone), other.
ROLES = {
    node: "control-plane" if {"master", "control-plane"} & set(roles)
    else "infra" if "infra" in roles
    else "worker" if node in WORKERS
    else "other"
    for node, roles in NODES.items()
}
ALLOCATABLE = {"cpu": 7.5, "memory": 32 * GI, "pods": 250}
SMALL = {"cpu": 4.0, "memory": 16 * GI, "pods": 250}


def container(name, cpu, memory, usage, working_set, cpu_limit=None, memory_limit=None, throttled=None):
    return {
        "name": name,
        "request": {"cpu": cpu, "memory": memory},
        "limit": {"cpu": cpu_limit, "memory": memory_limit},
        "usage": usage,
        "working_set": working_set,
        "throttled": throttled,
    }


def pod(namespace, name, node, phase, workload, kind, containers, request, limit=None):
    return {
        "namespace": namespace,
        "pod": name,
        "node": node,
        "phase": phase,
        "workload": workload,
        "kind": kind,
        "containers": containers,
        # What the scheduler counts: an init container that needs more, and the pod overhead.
        "request": request,
        "limit": limit or {},
    }


def api(name, node, usage, working_set):
    return pod(
        "app-a", name, node, "Running", "api", "deployment",
        [container("api", 0.5, 512 * MI, usage, working_set, 1.0, GI, 0.2)],
        {"cpu": 1.0, "memory": 512 * MI},  # an init container asks for 1 core
        {"cpu": 1.0, "memory": GI},
    )


PODS = [
    api("api-7d9f-x", "worker-0", 0.3, 300 * MI),
    api("api-7d9f-y", "worker-1", 0.5, 400 * MI),
    pod(
        "app-a", "db-0", "worker-2", "Running", "db", "statefulset",
        [
            container("db", 1.0, 2 * GI, 0.8, 1536 * MI, 2.0, 2 * GI, 0.05),
            container("exporter", 0.1, 64 * MI, 0.02, 30 * MI),
        ],
        {"cpu": 1.15, "memory": 2 * GI + 64 * MI},  # 0.05 cores of pod overhead
        {"cpu": 2.0, "memory": 2 * GI},
    ),
    *[
        pod(
            "monitoring", "agent-" + node, node, "Running", "agent", "daemonset",
            [container("agent", 0.05, 100 * MI, 0.01, 50 * MI)],
            {"cpu": 0.05, "memory": 100 * MI},
        )
        for node in NODES
    ],
    pod(
        "openshift-ingress", "router-default-5c-a", "infra-0", "Running", "router-default",
        "deployment", [container("router", 0.1, 256 * MI, 0.05, 128 * MI)],
        {"cpu": 0.1, "memory": 256 * MI},
    ),
    # Finished: counted nowhere, but kube-state-metrics still reports it.
    pod(
        "batch", "report-28", "worker-0", "Succeeded", "report", "job",
        [container("report", 0.2, 128 * MI, None, None)], {},
    ),
    # Not placed yet.
    pod(
        "app-b", "web-6f-z", None, "Pending", "web", "deployment",
        [container("web", 0.25, 256 * MI, None, None)], {"cpu": 0.25, "memory": 256 * MI},
    ),
    # A DeploymentConfig: the recording rule names it twice (see DUPLICATE_OWNERS).
    pod(
        "app-b", "pg-1-5n2n5", "worker-1", "Running", "pg", "deploymentconfig",
        [container("postgresql", 0.2, 256 * MI, 0.1, 200 * MI)], {"cpu": 0.2, "memory": 256 * MI},
    ),
]
# What OpenShift also reports for a pod of a DeploymentConfig: its ReplicationController, with the kind
# spelled differently. The collector must keep only the DeploymentConfig.
DUPLICATE_OWNERS = {("app-b", "pg-1-5n2n5"): ("pg-1", "ReplicationController")}
# A pod that moved: for a while kube-state-metrics still reports it on its old node too (seen on
# OpenShift 4, 2026-12-19, a StatefulSet pod). Here the old node is an infra node, so the expected
# values stay the same: the pod counts once, on its worker.
STALE_NODES = {("app-b", "pg-1-5n2n5"): ("infra-1", datetime(2026, 12, 10, 2, 0, tzinfo=UTC),
                                          datetime(2026, 12, 10, 2, 30, tzinfo=UTC))}
EXCLUDED = re.compile(r"^(openshift|kube)(-.*)?$|^default$")
NAMESPACES = ["app-a", "app-b", "batch", "monitoring", "openshift-ingress", "empty-dev"]
# metadata.creationTimestamp; empty-dev has no pods and is still collected.
CREATED = {
    namespace: datetime(2025, 3, 1, 8, 30, tzinfo=UTC) + timedelta(days=37 * index, seconds=index)
    for index, namespace in enumerate(NAMESPACES)
}


def ready(node, moment):
    """A worker and a control-plane node are not ready for an hour."""
    return not (node in ("worker-2", "master-1") and NOT_READY[0] <= moment < NOT_READY[1])


def restarts(item, name, moment):
    return 1 if item["pod"] == "db-0" and name == "db" and moment >= OOM_AT else 0


class OpenMetrics:
    def __init__(self):
        self.families = {}

    def add(self, name, labels, value_at):
        self.families.setdefault(name, []).append((labels, value_at))

    def write(self, path):
        moments = []
        moment = START
        while moment <= END:
            moments.append(moment)
            moment += timedelta(seconds=SCRAPE)
        with open(path, "w", encoding="utf-8") as stream:
            for name, series in self.families.items():
                for labels, value_at in series:
                    text = ",".join('%s="%s"' % item for item in sorted(labels.items()) if item[1])
                    for moment in moments:
                        value = value_at(moment)
                        if value is not None:
                            stream.write("%s{%s} %r %d\n" % (name, text, float(value), moment.timestamp()))
            stream.write("# EOF\n")


def raw():
    data = OpenMetrics()
    for node, roles in NODES.items():
        data.add("kube_node_info", {"node": node, "kernel_version": "5.14.0"}, lambda m: 1)
        for role in roles:
            data.add("kube_node_role", {"node": node, "role": role}, lambda m: 1)
        sizes = ALLOCATABLE if node in WORKERS else SMALL
        for resource, unit in (("cpu", "core"), ("memory", "byte"), ("pods", "integer")):
            data.add(
                "kube_node_status_allocatable",
                {"node": node, "resource": resource, "unit": unit},
                lambda m, v=sizes[resource]: v,
            )
        for status in ("true", "false", "unknown"):
            data.add(
                "kube_node_status_condition",
                {"node": node, "condition": "Ready", "status": status},
                lambda m, n=node, s=status: int((s == "true") == ready(n, m) and s != "unknown"),
            )
    for namespace in NAMESPACES:
        for phase in ("Active", "Terminating"):
            data.add(
                "kube_namespace_status_phase", {"namespace": namespace, "phase": phase},
                lambda m, p=phase: int(p == "Active"),
            )
        data.add(
            "kube_namespace_created", {"namespace": namespace},
            lambda m, c=CREATED[namespace]: c.timestamp(),
        )
    for item in PODS:
        ids = {"namespace": item["namespace"], "pod": item["pod"]}
        placed = dict(ids, node=item["node"] or "")
        data.add("kube_pod_info", dict(placed, host_ip="10.0.0.1"), lambda m: 1)
        if (item["namespace"], item["pod"]) in STALE_NODES:
            old, since, until = STALE_NODES[(item["namespace"], item["pod"])]
            data.add(
                "kube_pod_info", dict(ids, node=old, host_ip="10.0.0.2"),
                lambda m, s=since, u=until: 1 if s <= m < u else None,
            )
        for phase in ("Pending", "Running", "Succeeded", "Failed", "Unknown"):
            data.add(
                "kube_pod_status_phase", dict(ids, phase=phase),
                lambda m, p=phase, i=item: int(i["phase"] == p),
            )
        data.add(
            "namespace_workload_pod:kube_pod_owner:relabel",
            dict(ids, workload=item["workload"], workload_type=item["kind"]),
            lambda m: 1,
        )
        if (item["namespace"], item["pod"]) in DUPLICATE_OWNERS:
            workload, kind = DUPLICATE_OWNERS[(item["namespace"], item["pod"])]
            data.add(
                "namespace_workload_pod:kube_pod_owner:relabel",
                dict(ids, workload=workload, workload_type=kind),
                lambda m: 1,
            )
        for kind, values in (("request", item["request"]), ("limit", item["limit"])):
            for resource, value in values.items():
                data.add(
                    "kube_pod_resource_" + kind,
                    dict(placed, resource=resource, scheduler="default-scheduler", unit=""),
                    lambda m, v=value: v,
                )
        running = item["phase"] == "Running"
        for c in item["containers"]:
            own = dict(ids, container=c["name"])
            for kind in ("request", "limit"):
                for resource, value in c[kind].items():
                    if value is not None:
                        data.add(
                            "kube_pod_container_resource_%ss" % kind,
                            dict(own, node=item["node"] or "", resource=resource,
                                 unit="core" if resource == "cpu" else "byte"),
                            lambda m, v=value: v,
                        )
            if item["phase"] == "Pending":
                continue  # no container exists yet
            data.add(
                "kube_pod_container_status_restarts_total", own,
                lambda m, i=item, n=c["name"]: restarts(i, n, m),
            )
            if item["pod"] == "db-0" and c["name"] == "db":
                data.add(
                    "kube_pod_container_status_last_terminated_reason", dict(own, reason="OOMKilled"),
                    lambda m: 1 if m >= OOM_AT else None,
                )
            if not running:
                continue
            seen = dict(own, node=item["node"], image="registry.example/" + c["name"], id="/x")
            seconds = lambda m: (m - START).total_seconds()  # noqa: E731
            data.add(
                "container_cpu_usage_seconds_total", seen,
                lambda m, r=c["usage"]: r * seconds(m),
            )
            data.add("container_memory_working_set_bytes", seen, lambda m, v=c["working_set"]: v)
            if c["throttled"] is not None:
                data.add("container_cpu_cfs_periods_total", own, lambda m: 10 * seconds(m))
                data.add(
                    "container_cpu_cfs_throttled_periods_total", own,
                    lambda m, t=c["throttled"]: 10 * t * seconds(m),
                )
        if running:
            # The cgroup of the whole pod. Queries must leave it out.
            whole = dict(ids, node=item["node"], container="", id="/pod")
            data.add("container_cpu_usage_seconds_total", whole, lambda m: 50 * (m - START).total_seconds())
            data.add("container_memory_working_set_bytes", whole, lambda m: 99 * GI)
    return data


def expected():
    """Every OPIP value in the collected period: (metric, labels, timestamp) to value."""
    rows = []

    def add(metric, labels, moment, value):
        rows.append({"metric": metric, "labels": labels, "timestamp": moment.strftime("%Y-%m-%dT%H:%M:%SZ"), "value": value})

    def moments(step):
        moment = COLLECT[0]
        while moment < COLLECT[1]:
            yield moment
            moment += timedelta(seconds=step)

    placed = [p for p in PODS if p["node"] in WORKERS and p["phase"] == "Running"]
    for moment in moments(300):
        on = lambda key: sum(p["request"].get(key, 0) for p in placed)  # noqa: E731
        add("cluster_cpu_allocatable", {}, moment, 22.5)
        add("cluster_memory_allocatable", {}, moment, 3 * 32 * GI)
        add("cluster_pods_max", {}, moment, 750)
        add("cluster_cpu_request", {}, moment, round(on("cpu"), 4))
        add("cluster_memory_request", {}, moment, on("memory"))
        add("cluster_cpu_limit", {}, moment, round(sum(p["limit"].get("cpu", 0) for p in placed), 4))
        add("cluster_memory_limit", {}, moment, sum(p["limit"].get("memory", 0) for p in placed))
        add("cluster_cpu_usage", {}, moment, round(sum(c["usage"] for p in placed for c in p["containers"]), 4))
        add("cluster_memory_working_set", {}, moment, sum(c["working_set"] for p in placed for c in p["containers"]))
        add("cluster_pods_running", {}, moment, len(placed))
        add("cluster_pods_pending", {}, moment, sum(p["phase"] == "Pending" for p in PODS))
        add("cluster_workers_total", {}, moment, 3)
        add("cluster_workers_ready", {}, moment, sum(ready(n, moment) for n in WORKERS))
        add("cluster_nodes_total", {}, moment, len(NODES))
        add("cluster_nodes_ready", {}, moment, sum(ready(n, moment) for n in NODES))
        add("cluster_namespaces", {}, moment, len(NAMESPACES))
        for node in NODES:
            # A pod that moved counts on its worker, never on the old node (STALE_NODES).
            here = [p for p in PODS if p["node"] == node and p["phase"] == "Running"]
            labels = {"node": node, "node_role": ROLES[node]}
            sizes = ALLOCATABLE if node in WORKERS else SMALL
            add("node_cpu_allocatable", labels, moment, sizes["cpu"])
            add("node_memory_allocatable", labels, moment, sizes["memory"])
            add("node_pods_max", labels, moment, sizes["pods"])
            add("node_cpu_request", labels, moment, round(sum(p["request"]["cpu"] for p in here), 4))
            add("node_memory_request", labels, moment, sum(p["request"]["memory"] for p in here))
            add("node_cpu_usage", labels, moment, round(sum(c["usage"] for p in here for c in p["containers"]), 4))
            add("node_memory_usage", labels, moment, sum(c["working_set"] for p in here for c in p["containers"]))
            add("node_pods", labels, moment, len(here))
            add("node_ready", labels, moment, int(ready(node, moment)))
    kinds = {
        "deployment": "Deployment", "deploymentconfig": "DeploymentConfig", "statefulset": "StatefulSet",
        "daemonset": "DaemonSet", "job": "Job",
    }
    for moment in moments(900):
        for namespace in NAMESPACES:
            if not EXCLUDED.search(namespace):
                add("namespace_created", {"namespace": namespace}, moment, int(CREATED[namespace].timestamp()))
        workloads = {}
        for p in PODS:
            if EXCLUDED.search(p["namespace"]):
                continue  # the collector's default opip_namespace_exclude
            workloads.setdefault((p["namespace"], kinds[p["kind"]], p["workload"]), []).append(p)
        for (namespace, kind, name), pods in sorted(workloads.items()):
            own = {"namespace": namespace, "workload_kind": kind, "workload_name": name}
            running = [p for p in pods if p["phase"] == "Running"]
            add("workload_replicas", own, moment, len(running))
            for c in pods[0]["containers"]:
                labels = dict(own, container=c["name"])
                if pods[0]["phase"] != "Pending":
                    jumped = sum(
                        restarts(p, c["name"], moment) - restarts(p, c["name"], moment - timedelta(minutes=15))
                        for p in pods
                    )
                    add("container_restarts", labels, moment, jumped)
                    add("container_oom_kills", labels, moment, jumped)
                if not running:
                    continue
                values = [next(x for x in p["containers"] if x["name"] == c["name"]) for p in running]
                add("container_cpu_request", labels, moment, c["request"]["cpu"])
                add("container_memory_request", labels, moment, c["request"]["memory"])
                if c["limit"]["cpu"] is not None:
                    add("container_cpu_limit", labels, moment, c["limit"]["cpu"])
                    add("container_memory_limit", labels, moment, c["limit"]["memory"])
                    add("container_cpu_throttled", labels, moment, c["throttled"])
                usage = [x["usage"] for x in values]
                memory = [x["working_set"] for x in values]
                add("container_cpu_usage", labels, moment, round(sum(usage) / len(usage), 4))
                add("container_cpu_usage_max", labels, moment, max(usage))
                add("container_memory_working_set", labels, moment, sum(memory) // len(memory))
                add("container_memory_working_set_max", labels, moment, max(memory))
    return rows


def main():
    folder = sys.argv[1]
    raw().write(folder + "/cluster.om")
    with open(folder + "/expected.json", "w", encoding="utf-8") as stream:
        json.dump({"cluster_id": "nonprod-01", "period": [t.strftime("%Y-%m-%dT%H:%M:%SZ") for t in COLLECT], "values": expected()}, stream, separators=(",", ":"))


if __name__ == "__main__":
    main()
