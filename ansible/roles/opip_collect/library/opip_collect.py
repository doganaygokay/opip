#!/usr/bin/python
# -*- coding: utf-8 -*-
"""Collects the metrics of one OpenShift cluster from Thanos Querier and publishes OPIP batches.

Only the Python standard library is used, so the module runs in the default AWX execution
environment and on any host with Python 3.6 or later. The format is DATA_CONTRACT.md of OPIP.
"""

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r"""
module: opip_collect
short_description: Publish OpenShift metrics as OPIP batches
description:
  - Finds the periods of the last O(lookback_days) that have not been published yet, queries them
    from Thanos Querier or Prometheus, and writes one batch per period into
    O(output_root)/O(cluster_id), in the format of the OPIP data contract.
  - A batch is published atomically: data files first, the manifest last.
  - With O(mode=check) it only runs every query once and reports what it found.
options:
  mode: {type: str, choices: [collect, check], default: collect}
  cluster_id: {type: str, required: true}
  thanos_url: {type: str, description: Base URL without /api/v1. Empty means derived from api_url}
  api_url: {type: str, description: API address of the cluster, https://api.<domain>:6443}
  namespace_include: {type: str, default: "", description: Regular expression; empty means all}
  namespace_exclude: {type: str, default: "^(openshift|kube)(-.*)?$|^default$"}
  namespaces_per_query: {type: int, default: 20, description: Halved for a group that times out}
  token: {type: str, no_log: true, description: Bearer token of a service account}
  ca_file: {type: path, description: CA bundle that signed the certificate of thanos_url}
  validate_certs: {type: bool, default: true}
  output_root: {type: path, required: true, description: Shared folder, for example /mnt/opip}
  require_mount: {type: bool, default: true, description: Refuse an output_root that is no mount point}
  queries: {type: dict, required: true, description: Content of queries/openshift-4.yml}
  levels: {type: list, elements: str, default: [cluster, node, workload]}
  batch_minutes: {type: int, default: 60}
  lookback_days: {type: int, default: 14}
  since: {type: str, description: Start of an explicit backfill, YYYY-MM-DDTHH:MM:SSZ}
  until: {type: str, description: End of an explicit backfill, exclusive}
  delay_minutes: {type: int, default: 10, description: Newest minutes that are not collected yet}
  max_batches: {type: int, default: 48, description: Batches per run; the rest follows next run}
  timeout: {type: int, default: 60}
  retries: {type: int, default: 5}
  backoff_seconds: {type: float, default: 2}
"""

import errno
import gzip
import hashlib
import io
import json
import math
import os
import random
import re
import socket
import ssl
import stat
import time
import uuid
from datetime import datetime, timedelta

try:
    from datetime import timezone

    UTC = timezone.utc
except ImportError:  # pragma: no cover - Python 2 is not supported
    raise

try:
    from urllib.error import HTTPError, URLError
    from urllib.parse import urlencode
    from urllib.request import Request, urlopen
except ImportError:  # pragma: no cover
    raise

SCHEMA_VERSION = "1.2"
SOURCE = "ansible-awx"
LEVELS = ("cluster", "node", "workload")
UNITS = {"cores": 4, "bytes": 0, "count": 0, "ratio": 4, "seconds": 0}
CLUSTER_ID = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")
# Owner kinds of the recording rule namespace_workload_pod:kube_pod_owner:relabel.
KINDS = {
    "deployment": "Deployment",
    "deploymentconfig": "DeploymentConfig",
    "statefulset": "StatefulSet",
    "daemonset": "DaemonSet",
    "replicaset": "ReplicaSet",
    "replicationcontroller": "ReplicationController",
    "job": "Job",
    "cronjob": "CronJob",
}
RETRY_STATUS = (429, 500, 502, 503, 504)
LOCK_HOURS = 6


class CollectError(Exception):
    """A problem that a user has to solve; the message says which."""


class UnavailableError(CollectError):
    """Thanos did not answer in time, even after the retries. A smaller query may succeed."""


NAMESPACE = re.compile(r"^[a-z0-9]([-a-z0-9]{0,61}[a-z0-9])?$")
API_URL = re.compile(r"^https://api\.([^:/]+)(:\d+)?/?$")


def thanos_url_of(api_url):
    """The Thanos Querier route of OpenShift's default ingress domain, from the API address."""
    found = API_URL.match(api_url or "")
    if not found:
        raise CollectError(
            "Set opip_thanos_url: it cannot be derived from the API address %r" % (api_url,)
        )
    return "https://thanos-querier-openshift-monitoring.apps.%s" % found.group(1)


def namespace_matcher(names):
    """A label matcher for some namespaces; names were checked against NAMESPACE."""
    return 'namespace=~"%s"' % "|".join(names)


def parse_time(text):
    try:
        return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    except (TypeError, ValueError):
        raise CollectError("Time %r is not of the form 2026-12-17T10:00:00Z" % (text,))


def format_time(moment):
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def floor_time(moment, minutes):
    seconds = minutes * 60
    stamp = int(moment.timestamp()) // seconds * seconds
    return datetime.fromtimestamp(stamp, UTC)


class Thanos(object):
    """The query API of Thanos Querier or Prometheus, with retries and exponential backoff."""

    def __init__(self, url, token, ca_file, validate_certs, timeout, retries, backoff, sleep=None):
        if not url.startswith(("https://", "http://")):
            raise CollectError("thanos_url must start with https://")
        self.url = url.rstrip("/")
        self.token = token
        self.timeout = timeout
        self.retries = retries
        self.backoff = backoff
        self.sleep = sleep or time.sleep
        self.context = None
        if self.url.startswith("https://"):
            self.context = ssl.create_default_context(cafile=ca_file)
            if not validate_certs:
                self.context.check_hostname = False
                self.context.verify_mode = ssl.CERT_NONE
        self.warnings = []
        self.requests = 0

    def query_range(self, query, start, end, step, retries=None):
        return self._call(
            "query_range",
            {"query": query, "start": start.timestamp(), "end": end.timestamp(), "step": step},
            retries,
        )

    def query(self, query, moment, retries=None):
        return self._call("query", {"query": query, "time": moment.timestamp()}, retries)

    def _call(self, endpoint, form, retries=None):
        retries = self.retries if retries is None else retries
        # dedup: Thanos merges the replicas of Prometheus. partial_response=false: a missing store
        # fails the query instead of returning less. Prometheus ignores both.
        form = dict(form, dedup="true", partial_response="false")
        body = urlencode(form).encode()
        headers = {"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"}
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        attempt = 0
        while True:
            attempt += 1
            self.requests += 1
            problem = None
            try:
                request = Request(self.url + "/api/v1/" + endpoint, data=body, headers=headers)
                response = urlopen(request, timeout=self.timeout, context=self.context)
                payload = json.loads(response.read().decode("utf-8"))
                break
            except HTTPError as error:
                detail = _error_text(error)
                if error.code in (401, 403):
                    raise CollectError(
                        "Thanos refused the token (HTTP %d). The service account needs the role "
                        "cluster-monitoring-view. %s" % (error.code, detail)
                    )
                if error.code not in RETRY_STATUS:
                    raise CollectError("Query failed with HTTP %d: %s" % (error.code, detail))
                problem = "HTTP %d: %s" % (error.code, detail)
            except ssl.SSLError as error:
                raise CollectError("TLS check of %s failed: %s. Set ca_file." % (self.url, error))
            except (URLError, socket.timeout, ConnectionError) as error:
                reason = getattr(error, "reason", error)
                if isinstance(reason, ssl.SSLError):
                    raise CollectError(
                        "TLS check of %s failed: %s. Set ca_file." % (self.url, reason)
                    )
                problem = str(reason)
            except ValueError as error:
                problem = "the answer was no JSON: %s" % error
            if attempt > retries:
                raise UnavailableError(
                    "Thanos did not answer after %d attempts: %s" % (attempt, problem)
                )
            self.sleep(self.backoff * 2 ** (attempt - 1) * (1 + random.random() / 4))
        if payload.get("status") != "success":
            raise CollectError("Query failed: %s" % payload.get("error", payload))
        for warning in payload.get("warnings") or []:
            self.warnings.append(str(warning))
        return payload["data"]["result"]


def _error_text(error):
    try:
        return json.loads(error.read().decode("utf-8")).get("error", "")
    except Exception:  # noqa: BLE001 - the status code is enough then
        return ""


class Catalog(object):
    """The queries file: metric names, units, levels, labels and PromQL."""

    def __init__(self, document, levels, intervals=None):
        if not isinstance(document, dict) or document.get("version") != 1:
            raise CollectError("The queries file must have version: 1")
        self.levels = [level for level in LEVELS if level in levels]
        unknown = set(levels) - set(LEVELS)
        if unknown or not self.levels:
            raise CollectError("levels must be some of %s" % ", ".join(LEVELS))
        self.intervals = dict(document["intervals"])
        self.intervals.update(intervals or {})
        self.labels = document["labels"]
        placeholders = document.get("placeholders") or {}
        # Lists the namespaces of a period; workload queries run for groups of them.
        self.namespaces = document.get("namespaces")
        self.metrics = {}
        for name, spec in sorted(document["metrics"].items()):
            if spec["level"] not in self.levels or spec.get("enabled") is False:
                continue
            if spec["unit"] not in UNITS:
                raise CollectError("%s: unknown unit %s" % (name, spec["unit"]))
            if spec["labels"] not in self.labels:
                raise CollectError("%s: unknown labels %s" % (name, spec["labels"]))
            step = int(self.intervals[spec["level"]])
            query = spec["query"]
            # Placeholders may contain other placeholders, so replace until nothing changes.
            for _ in range(5):
                for key, value in placeholders.items():
                    query = query.replace("{%s}" % key, value)
            query = query.replace("{window}", "%ds" % step)
            if spec["level"] != "workload" or not self.namespaces:
                query = query.replace("{ns}", 'namespace!=""')
            if re.search(r"\{[a-z_]+\}", query.replace("{ns}", "")):
                raise CollectError("%s: unknown placeholder in %s" % (name, query))
            self.metrics[name] = dict(spec, query=" ".join(query.split()), step=step)

    def step(self, level):
        return int(self.intervals[level])

    def of(self, level):
        return [(name, spec) for name, spec in sorted(self.metrics.items()) if spec["level"] == level]


class Scope(object):
    """The namespaces whose workloads are collected, and how many go into one query."""

    def __init__(self, include, exclude, per_query):
        self.include = re.compile(include) if include else None
        self.exclude = re.compile(exclude) if exclude else None
        if per_query < 1:
            raise CollectError("namespaces_per_query must be at least 1")
        self.per_query = per_query
        self.splits = 0

    def choose(self, names, counts):
        chosen = []
        for name in names:
            if self.include and not self.include.search(name):
                continue
            if self.exclude and self.exclude.search(name):
                continue
            if not NAMESPACE.match(name):
                counts["without_labels"] += 1
                continue
            chosen.append(name)
        return chosen

    def run(self, ask, query, names):
        """ask(query, retries) for every group of names. A group that times out is halved, as
        Thanos answers 504 for queries over many namespaces."""
        if "{ns}" not in query:
            return ask(query, None)
        result = []
        for first in range(0, len(names), self.per_query):
            result += self._group(ask, query, names[first:first + self.per_query])
        return result

    def _group(self, ask, query, names):
        try:
            # A group of several is split rather than retried for long.
            return ask(query.replace("{ns}", namespace_matcher(names)), 1 if len(names) > 1 else None)
        except UnavailableError:
            if len(names) == 1:
                raise
            self.splits += 1
            half = len(names) // 2
            return self._group(ask, query, names[:half]) + self._group(ask, query, names[half:])


def namespaces_of(thanos, catalog, moment, seconds):
    """Namespaces that existed or had pods in the seconds before moment."""
    if not catalog.namespaces:
        return []
    query = " ".join(catalog.namespaces.replace("{window}", "%ds" % seconds).split())
    names = set(series.get("metric", {}).get("namespace", "") for series in thanos.query(query, moment))
    return sorted(names - {""})


def to_records(cluster_id, name, spec, labelmap, result, counts):
    """Prometheus series to lines of the contract. Missing values are left out, never zero."""
    decimals = UNITS[spec["unit"]]
    lines = []
    seen = set()
    for series in result:
        metric = series.get("metric", {})
        labels = {}
        for target, source in sorted(labelmap.items()):
            value = metric.get(source, "")
            if target == "workload_kind":
                value = KINDS.get(value.lower(), value[:1].upper() + value[1:])
            labels[target] = value
        if any(not value for value in labels.values()):
            counts["without_labels"] += 1
            continue
        key = tuple(sorted(labels.items()))
        if key in seen:
            # The query does not aggregate enough; the first series wins, like in the importer.
            counts["repeated_series"] += 1
            continue
        seen.add(key)
        encoded = json.dumps(labels, separators=(",", ":"), sort_keys=True)
        points = series.get("values") or ([series["value"]] if "value" in series else [])
        for stamp, text in points:
            value = float(text)
            if not math.isfinite(value):
                counts["not_finite"] += 1
                continue
            if value < 0:
                if value < -1e-6:
                    counts["negative"] += 1
                    continue
                value = 0.0
            value = round(value, decimals)
            number = int(value) if decimals == 0 else value
            moment = datetime.fromtimestamp(round(float(stamp)), UTC)
            lines.append(
                '{"schema_version":"%s","cluster_id":"%s","timestamp":"%s","metric_name":"%s",'
                '"value":%s,"unit":"%s","labels":%s,"quality":"valid"}\n'
                % (
                    SCHEMA_VERSION,
                    cluster_id,
                    format_time(moment),
                    name,
                    json.dumps(number),
                    spec["unit"],
                    encoded,
                )
            )
    return lines


class Folder(object):
    """The folder of one cluster below the shared root."""

    def __init__(self, root, cluster_id, require_mount, file_mode=0o644, dir_mode=0o755):
        if not CLUSTER_ID.match(cluster_id):
            raise CollectError(
                "cluster_id must be 1 to 63 lowercase letters, digits and hyphens: %r" % cluster_id
            )
        root = os.path.realpath(root)
        if not os.path.isdir(root):
            raise CollectError("The shared folder %s does not exist" % root)
        if require_mount and not _mounted(root):
            raise CollectError(
                "%s is not a mount point, so files would stay on this machine only. Mount the "
                "shared folder there, or set require_mount: false if it is on a local disk "
                "on purpose." % root
            )
        self.path = os.path.join(root, cluster_id)
        self.file_mode = file_mode
        self.dir_mode = dir_mode
        for name in ("manifests", "metrics"):
            self._folder(os.path.join(self.path, name))

    def covered(self):
        """Level to the period starts that are already published."""
        found = dict((level, set()) for level in LEVELS)
        folder = os.path.join(self.path, "manifests")
        for name in os.listdir(folder):
            if not name.endswith(".json"):
                continue
            try:
                with open(os.path.join(folder, name), "rb") as handle:
                    manifest = json.loads(handle.read().decode("utf-8"))
                for entry in manifest["files"]:
                    if entry["level"] in found:
                        found[entry["level"]].add(parse_time(entry["period_start"]))
            except (ValueError, KeyError, TypeError, CollectError, OSError):
                continue  # not ours or damaged; OPIP reports it, the period is collected again
        return found

    def publish(self, relative, data):
        """Write a file under a temporary name and rename it, so readers never see half of it."""
        target = os.path.join(self.path, relative)
        self._folder(os.path.dirname(target))
        temporary = "%s.%s.tmp" % (target, uuid.uuid4().hex[:8])
        handle = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, self.file_mode)
        try:
            with os.fdopen(handle, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.chmod(temporary, self.file_mode)
            os.replace(temporary, target)
        except BaseException:
            if os.path.exists(temporary):
                os.unlink(temporary)
            raise

    def _folder(self, path):
        """Create path and give it and every folder between it and the cluster folder dir_mode.

        Become often runs with umask 077, which would leave the folders readable by root only, so the
        files could not be copied to OPIP by anyone else.
        """
        _makedirs(path)
        while True:
            if stat.S_IMODE(os.stat(path).st_mode) != self.dir_mode:
                os.chmod(path, self.dir_mode)
            if os.path.normpath(path) == os.path.normpath(self.path) or len(path) <= len(self.path):
                return
            path = os.path.dirname(path)

    def lock(self):
        path = os.path.join(self.path, ".opip-collect.lock")
        for _ in range(2):
            try:
                handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
                os.write(handle, ("%s %d\n" % (socket.gethostname(), os.getpid())).encode())
                os.close(handle)
                return path
            except OSError as error:
                if error.errno != errno.EEXIST:
                    raise
                if time.time() - os.path.getmtime(path) > LOCK_HOURS * 3600:
                    os.unlink(path)  # left behind by a run that was killed
                    continue
                raise CollectError(
                    "Another collection of this cluster is running (%s). If none is, delete the "
                    "file; it expires after %d hours." % (path, LOCK_HOURS)
                )
        raise CollectError("Could not lock %s" % path)


def _mounted(path):
    while True:
        if os.path.ismount(path):
            return path != "/"
        parent = os.path.dirname(path)
        if parent == path:
            return False
        path = parent


def _makedirs(path):
    try:
        os.makedirs(path)
    except OSError as error:
        if error.errno != errno.EEXIST:
            raise


def compress(lines):
    buffer = io.BytesIO()
    with gzip.GzipFile(fileobj=buffer, mode="wb", mtime=0) as stream:
        stream.write("".join(lines).encode("utf-8"))
    return buffer.getvalue()


def plan(covered, levels, first, last, batch_minutes, max_batches):
    """Periods to collect: the newest first, so that data stays current, then the oldest, which
    disappear first from Prometheus. Returns (period start, levels) and the number left over."""
    width = timedelta(minutes=batch_minutes)
    missing = []
    start = first
    while start + width <= last:
        wanted = [level for level in levels if start not in covered[level]]
        if wanted:
            missing.append((start, wanted))
        start += width
    if not missing:
        return [], 0
    ordered = [missing[-1]] + missing[:-1]
    return ordered[:max_batches], max(len(missing) - max_batches, 0)


def collect_batch(thanos, catalog, scope, folder, cluster_id, start, levels, batch_minutes, counts):
    end = start + timedelta(minutes=batch_minutes)
    started = datetime.now(UTC)
    batch_id = "%s-%s" % (start.strftime("%Y%m%dT%H%M%SZ"), uuid.uuid4().hex[:6])
    # Everything is queried before anything is written: a failed query leaves no files behind.
    collected = []
    for level in levels:
        step = catalog.step(level)
        lines = []
        names = []
        if level == "workload":
            names = scope.choose(namespaces_of(thanos, catalog, end, batch_minutes * 60), counts)
        last = end - timedelta(seconds=step)

        def ask(query, retries, step=step, last=last):
            return thanos.query_range(query, start, last, step, retries)

        for name, spec in catalog.of(level):
            if level == "workload" and catalog.namespaces and not names:
                break  # no namespace in scope had pods
            result = scope.run(ask, spec["query"], names)
            lines += to_records(cluster_id, name, spec, catalog.labels[spec["labels"]], result, counts)
        collected.append((level, step, lines))
    files = []
    for level, step, lines in collected:
        data = compress(lines)
        relative = "metrics/%s/%s.%s.jsonl.gz" % (start.strftime("%Y/%m/%d"), batch_id, level)
        folder.publish(relative, data)
        files.append(
            {
                "path": relative,
                "level": level,
                "sha256": hashlib.sha256(data).hexdigest(),
                "bytes": len(data),
                "record_count": len(lines),
                "interval_seconds": step,
                "period_start": format_time(start),
                "period_end": format_time(end),
            }
        )
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "batch_id": batch_id,
        "cluster_id": cluster_id,
        "source": SOURCE,
        "dataset_id": None,
        "collection_started_at": format_time(started),
        "collection_finished_at": format_time(datetime.now(UTC)),
        "status": "complete",
        "record_count": sum(entry["record_count"] for entry in files),
        "files": files,
    }
    # Last: OPIP starts from manifests and never sees an unfinished batch.
    folder.publish(
        "manifests/%s.json" % batch_id, json.dumps(manifest, indent=2).encode("utf-8")
    )
    return {"batch_id": batch_id, "period_start": format_time(start), "records": manifest["record_count"]}


def window(params, now):
    batch = params["batch_minutes"]
    if params.get("until"):
        last = parse_time(params["until"])
    else:
        last = now - timedelta(minutes=params["delay_minutes"])
    last = floor_time(last, batch)
    if params.get("since"):
        first = parse_time(params["since"])
    else:
        first = last - timedelta(days=params["lookback_days"])
    first = floor_time(first, batch)
    if first >= last:
        raise CollectError("The period to collect is empty: since must be before until")
    return first, last


def check_settings(params, catalog):
    batch = params["batch_minutes"]
    if not 5 <= batch <= 1440:
        raise CollectError("batch_minutes must be between 5 and 1440")
    for level in catalog.levels:
        step = catalog.step(level)
        if step < 10 or (batch * 60) % step:
            raise CollectError(
                "The interval of %s (%d s) must divide batch_minutes (%d)" % (level, step, batch)
            )
        # Prometheus refuses more than 11,000 points per series.
        if batch * 60 // step > 11000:
            raise CollectError("batch_minutes is too long for the interval of %s" % level)
    if params["max_batches"] < 1 or params["lookback_days"] < 1:
        raise CollectError("max_batches and lookback_days must be at least 1")


def run(params, now=None, sleep=None):
    """Everything except Ansible itself, so it can be tested without it."""
    now = now or datetime.now(UTC)
    catalog = Catalog(params["queries"], params["levels"])
    check_settings(params, catalog)
    scope = Scope(
        params.get("namespace_include"),
        params.get("namespace_exclude"),
        params.get("namespaces_per_query") or 20,
    )
    thanos = Thanos(
        params.get("thanos_url") or thanos_url_of(params.get("api_url")),
        params.get("token"),
        params.get("ca_file"),
        params.get("validate_certs", True),
        params["timeout"],
        params["retries"],
        params["backoff_seconds"],
        sleep,
    )
    if params["mode"] == "check":
        return check(thanos, catalog, scope, params, now)
    folder = Folder(params["output_root"], params["cluster_id"], params["require_mount"])
    first, last = window(params, now)
    lock = folder.lock()
    counts = dict.fromkeys(("without_labels", "repeated_series", "not_finite", "negative"), 0)
    published = []
    try:
        todo, left = plan(
            folder.covered(), catalog.levels, first, last, params["batch_minutes"], params["max_batches"]
        )
        for start, levels in todo:
            try:
                published.append(
                    collect_batch(
                        thanos, catalog, scope, folder, params["cluster_id"], start, levels,
                        params["batch_minutes"], counts,
                    )
                )
            except CollectError as error:
                raise CollectError(
                    "Period %s: %s (%d batches were published before; the next run continues)"
                    % (format_time(start), error, len(published))
                )
    finally:
        os.unlink(lock)
    return {
        "changed": bool(published),
        "folder": folder.path,
        "period": [format_time(first), format_time(last)],
        "batches": published,
        "records": sum(batch["records"] for batch in published),
        "periods_left": left,
        "dropped": counts,
        "queries": thanos.requests,
        "split_queries": scope.splits,
        "thanos_url": thanos.url,
        "thanos_warnings": thanos.warnings[:20],
    }


def check(thanos, catalog, scope, params, now):
    """One instant query per metric: whether it returns data, how much, and the total."""
    moment = parse_time(params["until"]) if params.get("until") else now - timedelta(
        minutes=params["delay_minutes"]
    )
    report = {}
    counts = dict.fromkeys(("without_labels", "repeated_series", "not_finite", "negative"), 0)
    names = []
    if "workload" in catalog.levels:
        names = scope.choose(
            namespaces_of(thanos, catalog, moment, params["batch_minutes"] * 60), counts
        )

    def ask(query, retries):
        return thanos.query(query, moment, retries)

    for name, spec in sorted(catalog.metrics.items()):
        counts = dict.fromkeys(("without_labels", "repeated_series", "not_finite", "negative"), 0)
        no_scope = spec["level"] == "workload" and catalog.namespaces and not names
        result = [] if no_scope else scope.run(ask, spec["query"], names)
        lines = to_records(
            params["cluster_id"], name, spec, catalog.labels[spec["labels"]], result, counts
        )
        values = [json.loads(line)["value"] for line in lines]
        report[name] = {
            "series": len(values),
            "total": round(sum(values), 4) if values else None,
            "lowest": min(values) if values else None,
            "highest": max(values) if values else None,
            "example": json.loads(lines[0])["labels"] if lines else None,
            "dropped": dict((key, value) for key, value in counts.items() if value),
        }
    empty = sorted(name for name, found in report.items() if not found["series"])
    return {
        "changed": False,
        "time": format_time(moment),
        "thanos_url": thanos.url,
        "namespaces": len(names),
        "split_queries": scope.splits,
        "metrics": report,
        "without_data": empty,
        "thanos_warnings": thanos.warnings[:20],
    }


def main():  # pragma: no cover - exercised by the playbook tests
    from ansible.module_utils.basic import AnsibleModule

    module = AnsibleModule(
        argument_spec=dict(
            mode=dict(type="str", choices=["collect", "check"], default="collect"),
            cluster_id=dict(type="str", required=True),
            thanos_url=dict(type="str"),
            api_url=dict(type="str"),
            namespace_include=dict(type="str", default=""),
            namespace_exclude=dict(type="str", default=r"^(openshift|kube)(-.*)?$|^default$"),
            namespaces_per_query=dict(type="int", default=20),
            token=dict(type="str", no_log=True),
            ca_file=dict(type="path"),
            validate_certs=dict(type="bool", default=True),
            output_root=dict(type="path", required=True),
            require_mount=dict(type="bool", default=True),
            queries=dict(type="dict", required=True),
            levels=dict(type="list", elements="str", default=list(LEVELS)),
            batch_minutes=dict(type="int", default=60),
            lookback_days=dict(type="int", default=14),
            since=dict(type="str"),
            until=dict(type="str"),
            delay_minutes=dict(type="int", default=10),
            max_batches=dict(type="int", default=48),
            timeout=dict(type="int", default=60),
            retries=dict(type="int", default=5),
            backoff_seconds=dict(type="float", default=2.0),
        ),
        supports_check_mode=False,
    )
    try:
        result = run(module.params)
    except CollectError as error:
        module.fail_json(msg=str(error))
    if not module.params.get("validate_certs"):
        module.warn("TLS certificates are not checked. Set ca_file instead of validate_certs: false.")
    module.exit_json(**result)


if __name__ == "__main__":
    main()
