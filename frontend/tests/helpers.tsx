import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { vi } from "vitest";
import { App, newQueryClient } from "../src/App";
import type {
  Cluster,
  ClusterQuality,
  ClusterSummary,
  Health,
  HistorySeries,
  Job,
  Me,
  MetricHistory,
  NodeState,
  Page,
  Permission,
  Preset,
  Readiness,
  SyntheticDataset,
} from "../src/types/api";
import { NEW_CLUSTER_VALUES } from "../src/utils/syntheticForm";

const NOW = "2026-01-01T00:00:00Z";

export const health: Health = {
  status: "ok",
  version: "9.8.7",
  environment: "test",
  server_time: NOW,
};

export const ready: Readiness = {
  status: "ready",
  database: { status: "ok", latency_ms: 1.5, server_version: "17.0" },
  migrations: {
    status: "ok",
    current_revision: "0001",
    expected_revision: "0001",
  },
};

export const cluster: Cluster = {
  id: 1,
  cluster_id: "c-1",
  display_name: "Cluster One",
  description: null,
  environment: "TEST",
  network_zone: null,
  openshift_version: "4.20",
  group: { id: 1, name: "pair" },
  timezone: "UTC",
  enabled: false,
  source_type: "local_folder",
  folder_path: "/data/incoming/c-1",
  auto_import: false,
  import_interval_minutes: 15,
  last_import_success_at: null,
  last_import_failure_at: null,
  cpu_warning_pct: 80,
  memory_warning_pct: 80,
  pod_warning_pct: 80,
  headroom_pct: 20,
  min_coverage_pct: 90,
  hardware: null,
  active_dataset: null,
  created_at: NOW,
  updated_at: NOW,
};

export const summary: ClusterSummary = {
  cluster_id: "c-1",
  display_name: "Cluster One",
  environment: "TEST",
  enabled: true,
  dataset: { uid: "d-1", kind: "synthetic", name: "First" },
  timestamp: NOW,
  values: {
    cluster_cpu_request: 90,
    cluster_cpu_allocatable: 100,
    cluster_workers_total: 8,
  },
  cpu_warning_pct: 80,
  memory_warning_pct: 80,
  pod_warning_pct: 80,
  stale: null,
};

export const quality: ClusterQuality = {
  cluster_id: "c-1",
  display_name: "Cluster One",
  dataset: { uid: "d-2", kind: "real", name: "Collected" },
  source_folder: "/data/incoming/c-1",
  last_import_success_at: NOW,
  min_coverage_pct: 90,
  stale: true,
  batches_imported: 3,
  batches_rejected: 1,
  records_invalid: 4,
  records_duplicate: 5,
  levels: [
    {
      level: "cluster",
      computed_at: NOW,
      first_timestamp: NOW,
      last_timestamp: NOW,
      interval_seconds: 900,
      series_count: 13,
      expected_records: 24,
      actual_records: 19,
      coverage_pct: 79.16,
      suspect_records: 1,
      gap_count: 1,
      gaps: [{ start: NOW, end: "2026-01-01T06:00:00Z" }],
      missing_metrics: ["cluster_cpu_usage"],
    },
  ],
};

const EVERY_PERMISSION: Permission[] = [
  "capacity.view",
  "forecasts.view",
  "forecasts.run",
  "models.view",
  "models.run",
  "optimization.view",
  "optimization.run",
  "growth.view",
  "events.view",
  "events.edit",
  "data.view",
  "data.import",
  "clusters.manage",
  "network.manage",
  "synthetic.manage",
  "access.manage",
];

/** Signed in with the given permissions on all data; without a list, with all of them. */
export function me(permissions: Permission[] = EVERY_PERMISSION, login: Me["login"] = "none"): Me {
  return {
    username: "local",
    display_name: null,
    groups: [],
    roles: ["Administrator"],
    permissions: Object.fromEntries(
      permissions.map((item) => [item, { clusters: null, namespaces: null }]),
    ),
    login,
  };
}

export const job: Job = {
  id: "j-1",
  type: "generate",
  subject: "First",
  status: "running",
  progress: 0.426,
  message: "Importing c-1, batch 1 of 2",
  result: null,
  error: null,
  cancel_requested: false,
  attempts: 1,
  created_at: NOW,
  started_at: NOW,
  finished_at: null,
};

const preset = (scenario: string, title: string, noise: number): Preset => ({
  scenario,
  title,
  description: `About ${title}`,
  params: {
    name: title,
    scenario,
    seed: 42,
    days: 28,
    end_at: NOW,
    resolution_minutes: 15,
    workload_resolution_minutes: 60,
    timezone: "UTC",
    deployments: 30,
    containers_per_deployment: 1,
    daily_seasonality: 0.5,
    weekly_seasonality: 0.4,
    noise,
    over_allocation_pct: 100,
    under_provisioned_pct: 10,
    peaks_per_month: 2,
    events_per_month: 2,
    missing_pct: 1,
    duplicate_pct: 0,
    invalid_pct: 0,
    clusters: [{ ...NEW_CLUSTER_VALUES, cluster_id: "nonprod-01" }],
  },
});
export const presets = [
  preset("slow_growth", "Slowly growing", 0.05),
  preset("stable", "Stable", 0.1),
];

export const dataset: SyntheticDataset = {
  uid: "d-1",
  name: "First",
  created_at: NOW,
  parameters: { ...(presets[0] as Preset).params, seed: 7 },
  job: { ...job, status: "completed" },
  records: 1234,
  active_for: ["nonprod-01"],
};

export const emptyHistory: MetricHistory = {
  level: "cluster",
  start: null,
  end: null,
  interval_seconds: null,
  bucket_seconds: null,
  timestamps: [],
  series: [],
};

/** A series whose average is given; minimum and maximum lie one below and above. */
export function series(
  metric: string,
  average: (number | null)[],
  overrides: Partial<HistorySeries> = {},
): HistorySeries {
  const shift = (by: number) => average.map((value) => (value === null ? null : value + by));
  const known = average.filter((value) => value !== null);
  return {
    cluster_id: "c-1",
    display_name: "Cluster One",
    kind: "synthetic",
    metric,
    node: null,
    unit: "cores",
    average,
    minimum: shift(-1),
    maximum: shift(1),
    statistics: {
      average: known.reduce((sum, value) => sum + value, 0) / known.length,
      minimum: Math.min(...known) - 1,
      maximum: Math.max(...known) + 1,
      latest: known.at(-1) ?? 0,
    },
    ...overrides,
  };
}

export const history = (...items: HistorySeries[]): MetricHistory => ({
  level: "cluster",
  start: NOW,
  end: "2026-01-01T12:00:00Z",
  interval_seconds: 900,
  bucket_seconds: 10_800,
  timestamps: ["00", "03", "06", "09"].map((hour) => `2026-01-01T${hour}:00:00Z`),
  series: items,
});

export const node: NodeState = {
  node: "worker-1",
  role: "worker",
  status: "ready",
  last_seen: NOW,
  values: { node_cpu_request: 8, node_cpu_allocatable: 16 },
};

export const page = <T,>(items: T[]): Page<T> => ({
  items,
  total: items.length,
  limit: 200,
  offset: 0,
});
export const noClusters = page<Cluster>([]);

export const json =
  (body: unknown, status = 200) =>
  () =>
    Promise.resolve(
      new Response(JSON.stringify(body), {
        status,
        headers: { "content-type": "application/json" },
      }),
    );

type Handler = () => Promise<Response>;
export interface SentRequest {
  method: string;
  path: string;
  body: unknown;
}

/**
 * Replaces fetch and returns the requests that were sent. Keys are paths below /api/v1, with the
 * method in front unless it is GET. Other endpoints answer as a healthy, empty installation would.
 */
export function mockApi(overrides: Partial<Record<string, Handler>> = {}): SentRequest[] {
  const handlers: Partial<Record<string, Handler>> = {
    "/auth/me": json(me()),
    "/auth/state": json({ login: "ldap", brand_name: null, brand_logo: false }),
    "/health": json(health),
    "/ready": json(ready),
    "/clusters": json(noClusters),
    "/metrics/summary": json([]),
    "/metrics/history": json(emptyHistory),
    "/clusters/c-1/nodes": json([]),
    "/data-quality": json([]),
    "/jobs": json([]),
    "/events": json([]),
    "/events/suggestions": json([]),
    "/models/performance": json(page([])),
    "/imports": json(page([])),
    "/synthetic/presets": json(presets),
    "/synthetic/datasets": json([]),
    "POST /synthetic/estimate": json({
      records: 1000,
      database_bytes: 2 * 1024 ** 3,
      max_records: 5000,
    }),
    ...overrides,
  };
  const sent: SentRequest[] = [];
  vi.stubGlobal("fetch", (url: string, { method = "GET", body }: RequestInit = {}) => {
    const path = url.replace("/api/v1", "");
    sent.push({
      method,
      path,
      body: typeof body === "string" ? (JSON.parse(body) as unknown) : undefined,
    });
    const key = `${method === "GET" ? "" : `${method} `}${path.split("?")[0] ?? ""}`;
    const handler = handlers[key];
    if (!handler) throw new Error(`Unexpected request: ${method} ${url}`);
    return handler();
  });
  return sent;
}

/** Starts signed in with every permission, unless `signedIn` says otherwise (null: not signed in). */
export function renderApp(path = "/", { signedIn = me() }: { signedIn?: Me | null } = {}) {
  const client = newQueryClient();
  if (signedIn) client.setQueryData(["me"], signedIn);
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App client={client} />
    </MemoryRouter>,
  );
}
