import type {
  AuditEvent,
  Backtest,
  BacktestScores,
  BacktestSummary,
  BusinessEvent,
  Cluster,
  ClusterInput,
  ClusterQuality,
  ClusterSummary,
  ContainerUsage,
  Estimate,
  EventInput,
  EventSuggestion,
  FolderListing,
  GroupMapping,
  GroupView,
  NamespaceView,
  RemainingParams,
  RemainingView,
  Pool,
  PoolComparison,
  PoolForecast,
  PoolInput,
  ScenarioInput,
  ScenarioResult,
  Snapshot,
  SnapshotInput,
  Forecast,
  ForecastChart,
  ForecastInput,
  ForecastSummary,
  Health,
  HistorySelection,
  ImportBatch,
  ImportBatchDetail,
  ImportFilter,
  Job,
  Me,
  MetricHistory,
  NodeState,
  OptimizationFilters,
  OptimizationInput,
  OptimizationSummary,
  Page,
  PermissionGroup,
  Preset,
  Readiness,
  Recommendation,
  RecommendationDetail,
  Role,
  RoleInput,
  SourceCheck,
  SyntheticDataset,
  SyntheticParams,
  UserAccess,
} from "../types/api";
import { tm } from "../i18n";

const BASE_URL = "/api/v1";
/** Sent on window when the backend no longer knows the session. */
export const SIGNED_OUT = "opip:signed-out";
const TIMEOUT_MS = 15_000;
const LONG_TIMEOUT_MS = 30_000;

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number | null,
  ) {
    super(tm(message));
    this.name = "ApiError";
  }
}

interface RequestOptions {
  signal?: AbortSignal;
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  /** Also treat this status as an answer instead of an error. */
  alsoAccept?: number;
  /** For a request known to take long; at most the 30 seconds of the route and the database. */
  timeoutMs?: number;
}

/** FastAPI reports a refused field as a list of { loc, msg }. */
function readDetail(detail: unknown, status: number): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    return (detail as { loc: (string | number)[]; msg: string }[])
      .map(({ loc, msg }) => {
        const field = loc.slice(1).join(".");
        return (
          (field ? `${field}: ` : "") + tm(msg.replace(/^Value error, /, ""))
        );
      })
      .join("; ");
  }
  return `Request failed with status ${String(status)}.`;
}

async function request<T>(
  path: string,
  { signal, method = "GET", body, alsoAccept, timeoutMs = TIMEOUT_MS }: RequestOptions = {},
): Promise<T> {
  const timeout = AbortSignal.timeout(timeoutMs);
  let response: Response;
  try {
    response = await fetch(`${BASE_URL}${path}`, {
      method,
      headers: {
        Accept: "application/json",
        ...(body === undefined ? {} : { "Content-Type": "application/json" }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new ApiError("The OPIP backend did not respond.", null);
  }

  if (response.status === 204) return undefined as T;
  const isJson =
    response.headers.get("content-type")?.includes("application/json") ?? false;
  if (isJson && (response.ok || response.status === alsoAccept)) {
    return (await response.json()) as T;
  }
  // The reverse proxy answers with HTML when the backend container is down.
  if (!isJson)
    throw new ApiError("The OPIP backend is not reachable.", response.status);
  const { detail } = (await response.json()) as { detail?: unknown };
  // The session ended (expired, signed out elsewhere): the login form takes over.
  if (
    response.status === 401 &&
    path !== "/auth/login" &&
    path !== "/auth/me"
  ) {
    window.dispatchEvent(new Event(SIGNED_OUT));
  }
  throw new ApiError(readDetail(detail, response.status), response.status);
}

function query(params: Record<string, string | number | undefined>): string {
  const search = new URLSearchParams();
  for (const [name, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") search.set(name, String(value));
  }
  return search.size > 0 ? `?${search.toString()}` : "";
}

const at = encodeURIComponent;

function selectionQuery({
  clusterIds,
  metrics,
  node,
  days,
  start,
  end,
}: HistorySelection): string {
  const search = new URLSearchParams(query({ node, days, start, end }));
  for (const id of clusterIds) search.append("cluster_id", id);
  for (const metric of metrics) search.append("metric", metric);
  return search.toString();
}

export const api = {
  health: (signal: AbortSignal) => request<Health>("/health", { signal }),
  // 503 is a valid readiness answer: its body says which dependency is down.
  readiness: (signal: AbortSignal) =>
    request<Readiness>("/ready", { signal, alsoAccept: 503 }),

  clusters: (signal: AbortSignal) =>
    request<Page<Cluster>>("/clusters?limit=200", { signal }),
  cluster: (id: string, signal: AbortSignal) =>
    request<Cluster>(`/clusters/${at(id)}`, { signal }),
  createCluster: (body: ClusterInput & { cluster_id: string }) =>
    request<Cluster>("/clusters", { method: "POST", body }),
  updateCluster: (id: string, body: Partial<ClusterInput>) =>
    request<Cluster>(`/clusters/${at(id)}`, { method: "PATCH", body }),
  deleteCluster: (id: string) =>
    request<undefined>(`/clusters/${at(id)}`, { method: "DELETE" }),
  testSource: (id: string) =>
    request<SourceCheck>(`/clusters/${at(id)}/test-source`, { method: "POST" }),
  folders: (path: string | undefined, signal: AbortSignal) =>
    request<FolderListing>(`/folders${query({ path })}`, { signal }),

  jobs: (signal: AbortSignal) => request<Job[]>("/jobs?limit=20", { signal }),
  cancelJob: (id: string) =>
    request<Job>(`/jobs/${at(id)}/cancel`, { method: "POST" }),

  startImport: (clusterId: string) =>
    request<Job>("/imports", {
      method: "POST",
      body: { cluster_id: clusterId },
    }),
  imports: (filter: ImportFilter, signal: AbortSignal) =>
    request<Page<ImportBatch>>(`/imports${query({ ...filter })}`, { signal }),
  importDetail: (id: number, signal: AbortSignal) =>
    request<ImportBatchDetail>(`/imports/${String(id)}`, { signal }),

  presets: (signal: AbortSignal) =>
    request<Preset[]>("/synthetic/presets", { signal }),
  estimate: (body: SyntheticParams, signal: AbortSignal) =>
    request<Estimate>("/synthetic/estimate", { method: "POST", body, signal }),
  generate: (body: SyntheticParams) =>
    request<{ dataset_uid: string; job: Job }>("/synthetic/generate", {
      method: "POST",
      body,
    }),
  datasets: (signal: AbortSignal) =>
    request<SyntheticDataset[]>("/synthetic/datasets", { signal }),
  deleteDataset: (uid: string) =>
    request<Job>(`/synthetic/datasets/${at(uid)}`, { method: "DELETE" }),

  summaries: (signal: AbortSignal) =>
    request<ClusterSummary[]>("/metrics/summary", { signal }),
  history: (selection: HistorySelection, signal: AbortSignal) =>
    request<MetricHistory>(`/metrics/history?${selectionQuery(selection)}`, {
      signal,
    }),
  /** Address of a download, for a link. */
  exportUrl: (selection: HistorySelection) =>
    `${BASE_URL}/metrics/export?${selectionQuery(selection)}`,
  nodes: (clusterId: string, signal: AbortSignal) =>
    request<NodeState[]>(`/clusters/${at(clusterId)}/nodes`, { signal }),
  forecasts: (clusterId: string, signal: AbortSignal) =>
    request<Page<ForecastSummary>>(
      `/forecasts${query({ cluster_id: clusterId })}`,
      { signal },
    ),
  forecast: (id: string, signal: AbortSignal) =>
    request<Forecast>(`/forecasts/${at(id)}`, { signal }),
  forecastChart: (
    id: string,
    metric: string,
    historyDays: number | undefined,
    signal: AbortSignal,
  ) =>
    request<ForecastChart>(
      `/forecasts/${at(id)}/chart${query({ metric, history_days: historyDays })}`,
      { signal },
    ),
  startForecast: (body: ForecastInput) =>
    request<Job>("/forecasts", { method: "POST", body }),
  deleteForecast: (id: string) =>
    request<undefined>(`/forecasts/${at(id)}`, { method: "DELETE" }),
  events: (clusterId: string, signal: AbortSignal) =>
    request<BusinessEvent[]>(`/events${query({ cluster_id: clusterId })}`, {
      signal,
    }),
  eventSuggestions: (clusterId: string, signal: AbortSignal) =>
    request<EventSuggestion[]>(
      `/events/suggestions${query({ cluster_id: clusterId })}`,
      {
        signal,
      },
    ),
  /** Registers an event, or replaces the one with the given number. */
  saveEvent: ({ id, body }: { id: number | null; body: EventInput }) =>
    id === null
      ? request<BusinessEvent>("/events", { method: "POST", body })
      : request<BusinessEvent>(`/events/${String(id)}`, {
          method: "PUT",
          body,
        }),
  deleteEvent: (id: number) =>
    request<undefined>(`/events/${String(id)}`, { method: "DELETE" }),

  backtests: (clusterId: string, signal: AbortSignal) =>
    request<Page<BacktestSummary>>(
      `/models/performance${query({ cluster_id: clusterId })}`,
      {
        signal,
      },
    ),
  backtest: (id: string, signal: AbortSignal) =>
    request<Backtest>(`/models/performance/${at(id)}`, { signal }),
  backtestScores: (
    id: string,
    metric: string,
    horizonDays: number,
    signal: AbortSignal,
  ) =>
    request<BacktestScores>(
      `/models/performance/${at(id)}/scores${query({ metric, horizon_days: horizonDays })}`,
      { signal },
    ),
  startBacktest: (body: { cluster_id: string; use_events: boolean }) =>
    request<Job>("/models/performance", { method: "POST", body }),
  deleteBacktest: (id: string) =>
    request<undefined>(`/models/performance/${at(id)}`, { method: "DELETE" }),
  startOptimization: (body: OptimizationInput) =>
    request<Job>("/optimization/runs", { method: "POST", body }),
  optimizationSummary: (filters: OptimizationFilters, signal: AbortSignal) =>
    request<OptimizationSummary>(`/optimization/summary${query(filters)}`, {
      signal,
    }),
  recommendations: (
    filters: OptimizationFilters,
    limit: number,
    offset: number,
    signal: AbortSignal,
  ) =>
    request<Page<Recommendation>>(
      `/optimization/recommendations${query({ ...filters, limit, offset })}`,
      { signal },
    ),
  recommendation: (id: number, signal: AbortSignal) =>
    request<RecommendationDetail>(
      `/optimization/recommendations/${String(id)}`,
      { signal },
    ),
  containerUsage: (id: number, signal: AbortSignal) =>
    request<ContainerUsage>(
      `/optimization/recommendations/${String(id)}/usage`,
      { signal },
    ),
  /** Address of a download, for a link. */
  optimizationExport: (format: "csv" | "yaml", filters: OptimizationFilters) =>
    `${BASE_URL}/optimization/export.${format}${query(filters)}`,
  quality: (clusterId: string | undefined, signal: AbortSignal) =>
    request<ClusterQuality[]>(
      `/data-quality${query({ cluster_id: clusterId })}`,
      { signal },
    ),

  groups: (
    clusterId: string,
    days: number,
    environment: string,
    signal: AbortSignal,
  ) =>
    request<GroupView>(
      `/growth/clusters/${at(clusterId)}/groups${query({ days, environment })}`,
      // Long periods of large clusters take several seconds (ADR 015).
      { signal, timeoutMs: LONG_TIMEOUT_MS },
    ),
  namespaceCapacity: (
    clusterId: string,
    params: { days: number; window_days: number; threshold_pct: number; reserve_pct: number },
    signal: AbortSignal,
  ) =>
    request<NamespaceView>(`/growth/clusters/${at(clusterId)}/namespaces${query(params)}`, {
      signal,
      timeoutMs: LONG_TIMEOUT_MS,
    }),
  remainingCapacity: (clusterId: string, params: RemainingParams, signal: AbortSignal) =>
    request<RemainingView>(`/growth/clusters/${at(clusterId)}/remaining${query({ ...params })}`, {
      signal,
      timeoutMs: LONG_TIMEOUT_MS,
    }),
  groupsExportUrl: (clusterId: string, days: number) =>
    `${BASE_URL}/growth/clusters/${at(clusterId)}/groups.csv${query({ days })}`,
  mappings: (clusterId: string, signal: AbortSignal) =>
    request<GroupMapping[]>(`/growth/clusters/${at(clusterId)}/mappings`, {
      signal,
    }),
  saveMapping: ({
    clusterId,
    body,
  }: {
    clusterId: string;
    body: Omit<GroupMapping, "changed_by" | "updated_at">;
  }) =>
    request<GroupMapping>(`/growth/clusters/${at(clusterId)}/mappings`, {
      method: "PUT",
      body,
    }),
  deleteMapping: ({
    clusterId,
    namespace,
  }: {
    clusterId: string;
    namespace: string;
  }) =>
    request<undefined>(
      `/growth/clusters/${at(clusterId)}/mappings/${at(namespace)}`,
      {
        method: "DELETE",
      },
    ),
  scenario: ({ clusterId, body }: { clusterId: string; body: ScenarioInput }) =>
    request<ScenarioResult>(`/growth/clusters/${at(clusterId)}/scenario`, {
      method: "POST",
      body,
    }),
  pools: (signal: AbortSignal) => request<Pool[]>("/network/pools", { signal }),
  savePool: ({ id, body }: { id: number | null; body: PoolInput }) =>
    id === null
      ? request<Pool>("/network/pools", { method: "POST", body })
      : request<Pool>(`/network/pools/${String(id)}`, { method: "PUT", body }),
  deletePool: (id: number) =>
    request<undefined>(`/network/pools/${String(id)}`, { method: "DELETE" }),
  snapshots: (id: number, signal: AbortSignal) =>
    request<Snapshot[]>(`/network/pools/${String(id)}/snapshots`, { signal }),
  saveSnapshot: ({ id, body }: { id: number; body: SnapshotInput }) =>
    request<Snapshot>(`/network/pools/${String(id)}/snapshots`, {
      method: "POST",
      body,
    }),
  importSnapshots: ({ id, text }: { id: number; text: string }) =>
    request<Snapshot[]>(`/network/pools/${String(id)}/snapshots/csv`, {
      method: "POST",
      body: { text },
    }),
  deleteSnapshot: ({ id, snapshotId }: { id: number; snapshotId: number }) =>
    request<undefined>(
      `/network/pools/${String(id)}/snapshots/${String(snapshotId)}`,
      {
        method: "DELETE",
      },
    ),
  poolForecast: (id: number, comparison: PoolComparison, signal: AbortSignal) =>
    request<PoolForecast>(
      `/network/pools/${String(id)}/forecast${query({ ...comparison })}`,
      { signal },
    ),
  me: (signal: AbortSignal) => request<Me>("/auth/me", { signal }),
  login: (body: { username: string; password: string }) =>
    request<Me>("/auth/login", { method: "POST", body }),
  logout: () => request<undefined>("/auth/logout", { method: "POST" }),
  permissionGroups: (signal: AbortSignal) =>
    request<PermissionGroup[]>("/auth/permissions", { signal }),
  roles: (signal: AbortSignal) => request<Role[]>("/auth/roles", { signal }),
  saveRole: ({ id, body }: { id: number | null; body: RoleInput }) =>
    id === null
      ? request<Role>("/auth/roles", { method: "POST", body })
      : request<Role>(`/auth/roles/${String(id)}`, { method: "PUT", body }),
  deleteRole: (id: number) =>
    request<undefined>(`/auth/roles/${String(id)}`, { method: "DELETE" }),
  users: (signal: AbortSignal) =>
    request<UserAccess[]>("/auth/users", { signal }),
  endSessions: (username: string) =>
    request<undefined>(`/auth/users/${at(username)}/end-sessions`, {
      method: "POST",
    }),
  audit: (offset: number, signal: AbortSignal) =>
    request<Page<AuditEvent>>(`/auth/audit${query({ limit: 50, offset })}`, {
      signal,
    }),
};
