/** Mirrors the backend response models in backend/app/schemas. */

export interface Health {
  status: "ok";
  version: string;
  environment: string;
  server_time: string;
}

export interface Readiness {
  status: "ready" | "not_ready";
  database: {
    status: "ok" | "unavailable";
    latency_ms: number | null;
    server_version: string | null;
  };
  migrations: {
    status: "ok" | "out_of_date" | "unknown";
    current_revision: string | null;
    expected_revision: string | null;
  };
}

export const ENVIRONMENTS = ["PROD", "NONPROD", "DEV", "TEST", "UAT"] as const;
export const SOURCE_TYPES = ["synthetic", "local_folder", "shared_folder"] as const;

export interface DatasetRef {
  uid: string;
  kind: "synthetic" | "real";
  name: string;
}

export interface Hardware {
  worker_model: string | null;
  cpu_cores_per_node: number | null;
  memory_gib_per_node: number | null;
}

/** Fields of a cluster that the user edits. */
export interface ClusterInput {
  display_name: string;
  description: string | null;
  environment: (typeof ENVIRONMENTS)[number];
  network_zone: string | null;
  openshift_version: string | null;
  group_name: string | null;
  timezone: string;
  enabled: boolean;
  source_type: (typeof SOURCE_TYPES)[number];
  folder_path: string | null;
  auto_import: boolean;
  import_interval_minutes: number;
  cpu_warning_pct: number;
  memory_warning_pct: number;
  pod_warning_pct: number;
  headroom_pct: number;
  min_coverage_pct: number;
  hardware: Hardware | null;
}

export interface Cluster extends Omit<ClusterInput, "group_name"> {
  id: number;
  cluster_id: string;
  group: { id: number; name: string } | null;
  last_import_success_at: string | null;
  last_import_failure_at: string | null;
  active_dataset: DatasetRef | null;
  created_at: string;
  updated_at: string;
}

export interface SourceCheck {
  ok: boolean;
  message: string;
  folder_path: string | null;
  batches_found: number;
  batches_new: number;
  unreadable_manifests: number;
  files_found: number;
  supported_formats: string[];
  first_timestamp: string | null;
  last_timestamp: string | null;
}

export interface FolderListing {
  root: string;
  path: string;
  folders: { name: string; path: string; has_batches: boolean }[];
  truncated: boolean;
}

export interface Job {
  id: string;
  type: "import" | "generate" | "delete_dataset" | "forecast" | "backtest" | "optimize";
  subject: string | null;
  status: "queued" | "running" | "completed" | "failed" | "cancelled";
  progress: number;
  message: string | null;
  result: Record<string, number | string> | null;
  error: string | null;
  cancel_requested: boolean;
  attempts: number;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface ImportFilter {
  cluster_id?: string;
  status?: string;
  limit: number;
  offset: number;
}

export interface ImportBatch {
  id: number;
  batch_id: string;
  cluster_id: string;
  source: "synthetic" | "real" | null;
  status: "imported" | "rejected";
  reason: string | null;
  records_read: number;
  records_imported: number;
  records_duplicate: number;
  records_invalid: number;
  started_at: string;
  finished_at: string;
  job_id: string | null;
}

export type MetricLevel = "cluster" | "node" | "workload";

export interface ImportBatchDetail extends ImportBatch {
  files: {
    path: string;
    level: MetricLevel;
    size_bytes: number;
    interval_seconds: number;
    period_start: string;
    period_end: string;
  }[];
  invalid_samples: { file: string; line: number; reason: string }[];
}

export interface SyntheticCluster {
  cluster_id: string;
  worker_nodes: number;
  cpu_per_node: number;
  memory_gib_per_node: number;
  max_pods_per_node: number;
  cpu_request: number;
  memory_request_gib: number;
  pods: number;
  namespaces: number;
  cpu_growth_per_day: number;
  memory_growth_gib_per_day: number;
  pod_growth_per_day: number;
  traffic_weight: number;
}

export interface SyntheticParams {
  name: string;
  scenario: string;
  seed: number;
  days: number;
  end_at: string | null;
  resolution_minutes: number;
  workload_resolution_minutes: number;
  timezone: string;
  deployments: number;
  containers_per_deployment: number;
  daily_seasonality: number;
  weekly_seasonality: number;
  noise: number;
  over_allocation_pct: number;
  under_provisioned_pct: number;
  peaks_per_month: number;
  events_per_month: number;
  missing_pct: number;
  duplicate_pct: number;
  invalid_pct: number;
  clusters: SyntheticCluster[];
}

export interface Preset {
  scenario: string;
  title: string;
  description: string;
  params: SyntheticParams;
}

export interface Estimate {
  records: number;
  database_bytes: number;
  max_records: number;
}

export interface SyntheticDataset {
  uid: string;
  name: string;
  created_at: string;
  parameters: SyntheticParams;
  job: Job | null;
  records: number;
  active_for: string[];
}

export interface ClusterSummary {
  cluster_id: string;
  display_name: string;
  environment: string;
  enabled: boolean;
  dataset: DatasetRef | null;
  timestamp: string | null;
  /** Null for synthetic data and without data. */
  stale: boolean | null;
  /** Metrics without data are absent, never zero. */
  values: Partial<Record<string, number>>;
  cpu_warning_pct: number;
  memory_warning_pct: number;
  pod_warning_pct: number;
}

export interface LevelQuality {
  level: MetricLevel;
  computed_at: string;
  first_timestamp: string;
  last_timestamp: string;
  interval_seconds: number;
  series_count: number;
  expected_records: number;
  actual_records: number;
  coverage_pct: number;
  suspect_records: number;
  gap_count: number;
  gaps: { start: string; end: string }[];
  missing_metrics: string[];
}

export interface ClusterQuality {
  cluster_id: string;
  display_name: string;
  dataset: DatasetRef | null;
  source_folder: string | null;
  last_import_success_at: string | null;
  min_coverage_pct: number;
  stale: boolean | null;
  batches_imported: number;
  batches_rejected: number;
  records_invalid: number;
  records_duplicate: number;
  levels: LevelQuality[];
}

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export type Unit = "cores" | "bytes" | "count" | "ratio";

export interface HistorySelection {
  clusterIds: string[];
  /** Metric names, or "a/b" for the ratio of two metrics. */
  metrics: string[];
  node?: string;
  /** Either a start, or a number of days before the end. */
  days?: number;
  start?: string;
  /** Exclusive; the newest data when omitted. */
  end?: string;
}

export interface HistorySeries {
  cluster_id: string;
  display_name: string;
  kind: "synthetic" | "real";
  metric: string;
  node: string | null;
  unit: Unit;
  average: (number | null)[];
  minimum: (number | null)[];
  maximum: (number | null)[];
  statistics: {
    average: number;
    minimum: number;
    maximum: number;
    latest: number;
  };
}

export interface MetricHistory {
  level: MetricLevel;
  start: string | null;
  end: string | null;
  interval_seconds: number | null;
  bucket_seconds: number | null;
  timestamps: string[];
  series: HistorySeries[];
}

export type NodeRole = "control-plane" | "infra" | "worker" | "other";

export interface NodeState {
  node: string;
  /** Only worker nodes count towards capacity. */
  role: NodeRole;
  status: "ready" | "not_ready" | "removed" | "unknown";
  last_seen: string;
  values: Partial<Record<string, number>>;
}

export type ForecastModel =
  "naive" | "seasonal_naive" | "exponential_smoothing" | "linear" | "huber" | "theil_sen";
/** auto: the best model in tests on past data, for every metric. */
export type ModelChoice = ForecastModel | "auto";
export type Evidence = "sufficient" | "limited" | "none";

export interface ForecastInput {
  cluster_id: string;
  model: ModelChoice;
  horizon_days: number;
  /** Null: everything that is stored. */
  training_days: number | null;
  /** Null: the setting of the cluster. */
  headroom_pct: number | null;
  /** Null: all events that are not hypothetical. */
  event_ids: number[] | null;
  /** Forecast from this many days ago, to compare with what followed. */
  holdout_days: number;
}

export type CrossingStatus = "exceeded" | "reached" | "beyond_horizon" | "not_growing";

export interface Crossing {
  threshold_pct: number;
  peak: CrossingStatus;
  peak_at: string | null;
  average: CrossingStatus;
  average_at: string | null;
  earliest_at: string | null;
}

export interface NodeRequirement {
  current: number;
  planned: number;
  required: number;
  required_upper: number | null;
  additional: number;
  resources: {
    metric: string;
    demand: number;
    demand_upper: number | null;
    per_node: number;
    nodes: number;
    nodes_upper: number | null;
    additional_capacity: number;
  }[];
}

export interface EventEffect {
  event_id: number;
  name: string;
  amount: number;
  /** From the history; otherwise as stated with the event. */
  estimated: boolean;
  low: number | null;
  high: number | null;
}

export interface Accuracy {
  hours: number;
  until: string;
  mae: number;
  wape: number | null;
  /** Positive: the forecast was too high. */
  bias: number;
  coverage_80: number | null;
  coverage_95: number | null;
}

export interface ForecastSeries {
  metric_name: string;
  unit: Unit;
  model: ForecastModel;
  selection: { evidence: Evidence; reason: string } | null;
  current: number;
  capacity: number | null;
  level: number;
  level_at_end: number;
  peak: number;
  growth_per_day: number;
  growth_low: number | null;
  growth_high: number | null;
  effects: EventEffect[];
  without_events: {
    level: number;
    peak: number;
    growth_per_day: number;
    crossings: Crossing[];
  } | null;
  accuracy: Accuracy | null;
  coverage_pct: number;
  interval_days: number;
  crossings: Crossing[];
  warnings: string[];
}

export interface ForecastSummary {
  id: string;
  cluster_id: string;
  display_name: string;
  dataset: DatasetRef;
  model: ModelChoice;
  horizon_days: number;
  headroom_pct: number;
  training_start: string;
  origin: string;
  created_at: string;
  warnings: string[];
}

export interface Forecast extends ForecastSummary {
  nodes: NodeRequirement | null;
  events: Omit<BusinessEvent, "cluster_id" | "description" | "impacts">[];
  series: ForecastSeries[];
}

type Values = (number | null)[];

export interface ForecastChart {
  metric_name: string;
  unit: Unit;
  origin: string;
  bucket_seconds: number;
  timestamps: string[];
  observed: Values;
  capacity: Values;
  fitted: Values;
  forecast: Values;
  without_events: Values;
  lower_80: Values;
  upper_80: Values;
  lower_95: Values;
  upper_95: Values;
}

export type EventKind = "pulse" | "step" | "ramp" | "seasonal" | "capacity";

export interface EventInput {
  cluster_id: string;
  name: string;
  description: string | null;
  kind: EventKind;
  starts_at: string;
  ends_at: string | null;
  repeat_days: number | null;
  /** Metric to its expected change in the unit of the metric, per day for a ramp. */
  impacts: Partial<Record<string, number>>;
  /** Only part of a forecast when chosen. */
  hypothetical: boolean;
}

export interface BusinessEvent extends EventInput {
  id: number;
}

export interface EventSuggestion {
  kind: "pulse" | "step";
  starts_at: string;
  ends_at: string | null;
  changes: Partial<Record<string, number>>;
}

export interface BacktestSummary {
  id: string;
  cluster_id: string;
  display_name: string;
  dataset: DatasetRef;
  data_start: string;
  data_end: string;
  events: string[];
  created_at: string;
}

export interface Backtest extends BacktestSummary {
  coverage: Partial<Record<string, number>>;
  selections: {
    metric_name: string;
    horizon_days: number;
    model: ForecastModel;
    evidence: Evidence;
    reason: string;
  }[];
}

export interface ModelScore {
  model: ForecastModel;
  training_days: number | null;
  windows: number;
  independent: number;
  evidence: Evidence;
  observations: number;
  mae: number;
  rmse: number;
  mape: number | null;
  wape: number | null;
  mase: number | null;
  bias: number;
  coverage_80: number | null;
  coverage_95: number | null;
  autocorrelation: number | null;
  /** Hourly errors at 5, 25, 50, 75 and 95 percent. */
  quantiles: number[];
  tests: {
    origin: string;
    mae: number;
    bias: number;
    last_day: string;
    predicted: number;
    actual: number | null;
  }[];
}

export interface BacktestScores {
  metric_name: string;
  unit: Unit;
  horizon_days: number;
  models: ModelScore[];
  training_windows: ModelScore[];
}

export type OptimizationResource = "cpu" | "memory";
export type Decision = "reduce" | "increase" | "keep" | "none";
export type Risk = "low" | "medium" | "high";
export type Reason =
  | "below_request"
  | "above_request"
  | "fits"
  | "small_margin"
  | "no_request"
  | "throttled"
  | "oom_kills"
  | "leak"
  | "growing"
  | "unstable"
  | "short_history"
  | "low_coverage"
  | "not_running"
  | "not_measured";
export type Flag =
  | "throttled"
  | "autoscaled"
  | "critical"
  | "short_period"
  | "large_cut"
  | "peaks_above"
  | "rising"
  | "oom_kills"
  | "leak"
  | "growing"
  | "restarts"
  | "average_only";

export interface OptimizationInput {
  cluster_id: string;
  days: number;
  cpu_margin_pct: number;
  memory_margin_pct: number;
  critical_namespaces: string[];
}

/** Query parameters; `min_gain` is in cores or bytes. */
export type OptimizationFilters = Partial<
  Record<
    | "cluster_id"
    | "kind"
    | "environment"
    | "namespace"
    | "search"
    | "resource"
    | "decision"
    | "risk"
    | "min_gain"
    | "min_coverage_pct"
    | "issue"
    | "sort",
    string
  >
>;

export interface OptimizationRun {
  id: string;
  cluster_id: string;
  display_name: string;
  environment: string;
  dataset: DatasetRef;
  period_start: string;
  period_end: string;
  cpu_margin_pct: number;
  memory_margin_pct: number;
  min_coverage_pct: number;
  critical: string[];
  created_at: string;
}

/** Of the busiest replica, except the mean, which is over all replicas. */
export interface UsageStatistics {
  mean: number;
  minimum: number;
  p50: number;
  p75: number;
  p90: number;
  p95: number;
  p99: number;
  maximum: number;
  deviation: number;
  startup: number | null;
}

/** CPU in cores, memory in bytes. Per replica, except the gain. */
export interface Advice {
  request: number | null;
  limit: number | null;
  decision: Decision;
  reason: Reason;
  recommended: number | null;
  /** Null: leave the limit as it is. */
  recommended_limit: number | null;
  risk: Risk | null;
  flags: Flag[];
  usage: UsageStatistics | null;
  /** Freed request of all replicas; negative when more is needed. */
  gain: number;
}

export interface Recommendation {
  id: number;
  cluster_id: string;
  namespace: string;
  workload_kind: string;
  workload_name: string;
  container: string;
  replicas: number;
  autoscaled: boolean;
  critical: boolean;
  days: number;
  coverage_pct: number;
  restarts: number;
  oom_kills: number;
  throttled_mean: number | null;
  throttled_p95: number | null;
  cpu: Advice;
  memory: Advice;
}

export interface RecommendationDetail extends Recommendation {
  run: OptimizationRun;
  yaml: string | null;
}

/** Sums over all replicas. */
export interface ResourceTotals {
  request: number;
  recommended: number;
  freed: number;
  added: number;
  freed_by_risk: Record<Risk, number>;
  by_decision: Record<Decision, number>;
}

export interface OptimizationSummary {
  kind: "real" | "synthetic" | null;
  runs: OptimizationRun[];
  containers: number;
  workloads: number;
  cpu: ResourceTotals;
  memory: ResourceTotals;
  cluster_cpu_request: number | null;
  cluster_memory_request: number | null;
  throttled: number;
  oom_risk: number;
  no_recommendation: number;
  namespaces: {
    cluster_id: string;
    namespace: string;
    containers: number;
    cpu_request: number;
    cpu_gain: number;
    memory_request: number;
    memory_gain: number;
  }[];
}

/** Usage of one container for a chart. Null where nothing was measured. */
export interface ContainerUsage {
  bucket_seconds: number;
  timestamps: string[];
  cpu_average: (number | null)[];
  cpu_busiest: (number | null)[];
  memory_average: (number | null)[];
  memory_busiest: (number | null)[];
}

/** What a role can allow (backend app/auth/permissions.py). */
export type Permission =
  | "capacity.view"
  | "forecasts.view"
  | "forecasts.run"
  | "models.view"
  | "models.run"
  | "optimization.view"
  | "optimization.run"
  | "growth.view"
  | "events.view"
  | "events.edit"
  | "data.view"
  | "data.import"
  | "clusters.manage"
  | "network.manage"
  | "synthetic.manage"
  | "access.manage";

/** Null: all clusters or all namespaces. */
export interface Scope {
  clusters: string[] | null;
  namespaces: string[] | null;
}

export interface Me {
  username: string;
  display_name: string | null;
  groups: string[];
  roles: string[];
  permissions: Partial<Record<Permission, Scope>>;
  login: "none" | "ldap";
}

/** Public: whether a login is needed, and the organisation the deployment names. */
export interface LoginState {
  login: "none" | "ldap";
  brand_name: string | null;
  brand_logo: boolean;
}

export interface PermissionGroup {
  area: string;
  permissions: Permission[];
}

export interface RoleInput {
  name: string;
  description: string | null;
  permissions: Permission[];
  clusters: string[];
  namespaces: string[];
  groups: string[];
}

export interface Role extends RoleInput {
  id: number;
  built_in: boolean;
  updated_at: string;
}

export interface UserAccess {
  username: string;
  display_name: string | null;
  email: string | null;
  groups: string[];
  roles: string[];
  permissions: Permission[];
  first_login_at: string;
  last_login_at: string;
  open_sessions: number;
}

export interface AuditEvent {
  id: number;
  at: string;
  username: string | null;
  action: string;
  detail: Record<string, unknown>;
}

// --- Application growth and EgressIP pools (ADR 015) ---------------------------------------------

export type Environment = "dev" | "test" | "uat" | "preprod";
export type GroupMetric =
  | "cpu_request"
  | "cpu_usage"
  | "cpu_limit"
  | "memory_request"
  | "memory_working_set"
  | "memory_limit"
  | "pods";
export type GrowthResource =
  "cpu_request" | "memory_request" | "pods" | "cpu_usage" | "memory_working_set";

export interface GroupStatistics {
  mean: number | null;
  median: number | null;
  p90: number | null;
  p95: number | null;
  maximum: number | null;
  samples: number;
  coverage: number;
}

export interface TypicalGroup {
  mean: number | null;
  median: number | null;
  groups: number;
  measured_empty: number;
  without_data: number;
}

export interface GroupEnvironment {
  environment: string;
  namespace: string;
  source: "manual" | "app_id" | "suffix";
  first_observed: string | null;
  last_observed: string | null;
  /** metadata.creationTimestamp from the namespace inventory (ADR 016). */
  created?: string | null;
}

export interface ApplicationGroup {
  name: string;
  environments: GroupEnvironment[];
  first_observed: string | null;
  /** The earliest creation time of its environments. */
  created?: string | null;
  consumption: Partial<Record<GroupMetric, GroupStatistics>>;
}

export interface GroupView {
  cluster_id: string;
  display_name: string;
  dataset: DatasetRef | null;
  /** The role sees some namespaces only. */
  partial: boolean;
  period_start: string | null;
  period_end: string | null;
  bucket_seconds: number;
  environment: Environment | null;
  groups: ApplicationGroup[];
  typical: Partial<Record<GroupMetric, TypicalGroup>>;
  environments_per_group: number | null;
  unmatched: string[];
  system: string[];
  conflicts: { group: string; environment: string; namespaces: string[] }[];
  observed_since: string | null;
  openings_counted_from: string | null;
  openings: {
    group: string;
    environment: string;
    kind: "opened" | "expanded";
    at: string;
  }[];
  business: { clusters: string[]; groups: number } | null;
  /** Hours before this time are still being summarised after an upgrade; null when all are. */
  pending_before: string | null;
}

// --- Namespace capacity (ADR 016) -----------------------------------------------------------------

export type RoomResource = "cpu_request" | "memory_request" | "pods";

export interface NamespaceLife {
  namespace: string;
  group: string | null;
  environment: Environment | null;
  created: string;
  age_days: number;
  first_seen: string;
  last_seen: string;
  closed: boolean;
  consumption: Partial<Record<RoomResource, number | null>>;
}

export interface NamespaceRate {
  window_days: number;
  covered_days: number;
  events: number;
  per_day: number | null;
  per_month: number | null;
  /** False: the source starts inside the window. */
  complete: boolean;
}

export interface NamespaceRoom {
  resource: RoomResource;
  unit: Unit;
  present: number | null;
  capacity: number | null;
  limit: number | null;
  per_namespace: number | null;
  fits: number | null;
  planning: LimitCrossing;
  full: LimitCrossing;
}

export interface NamespaceView {
  cluster_id: string;
  dataset: DatasetRef | null;
  partial: boolean;
  source: "inventory" | "none";
  inventory_since: string | null;
  inventory_newest: string | null;
  origin: string | null;
  stale: boolean | null;
  period_start: string | null;
  period_end: string | null;
  window_days: number;
  threshold_pct: number;
  reserve_pct: number;
  days_per_month: number;
  namespaces: NamespaceLife[];
  existing: number;
  openings: NamespaceRate[];
  closings: NamespaceRate[];
  group_openings: NamespaceRate[];
  opened_per_day: number | null;
  closed_per_day: number;
  closings_assumed: boolean;
  per_namespace: Partial<
    Record<
      RoomResource,
      {
        mean: number | null;
        median: number | null;
        namespaces: number;
        without_data: number;
      }
    >
  >;
  rooms: NamespaceRoom[];
  fit: {
    by_resource: Partial<Record<RoomResource, number | null>>;
    namespaces: number | null;
    limited_by: RoomResource | null;
    conditional: boolean;
  };
}

export interface GroupMapping {
  namespace: string;
  group_name: string;
  environment: Environment;
  changed_by: string | null;
  updated_at: string;
}

export type CaseName = "low" | "base" | "high";

export interface ScenarioCaseInput {
  name: CaseName;
  new_groups_per_month: number;
  closed_groups_per_month: number;
  new_environments_per_month: number;
}

export interface ScenarioInput {
  horizon_days: number;
  lead_days: number;
  threshold_pct: number;
  reserve_pct: number;
  per_group: Partial<Record<GrowthResource, number | null>>;
  environments_per_group: number | null;
  cases: ScenarioCaseInput[];
}

export type LimitStatus =
  "exceeded" | "reached" | "beyond_horizon" | "not_growing" | "no_capacity" | "no_data";

export interface LimitCrossing {
  pct: number;
  status: LimitStatus;
  day: number | null;
  at: string | null;
}

export interface Planning {
  limit: number;
  status: LimitStatus;
  day: number | null;
  at: string | null;
  request_by_day: number | null;
  request_by: string | null;
  overdue: boolean;
}

export interface CaseResult {
  name: CaseName;
  change_per_day: number;
  path: number[];
  crossings: LimitCrossing[];
  planning: Planning;
  horizons: { days: number; demand: number; share: number | null }[];
}

export interface ResourceResult {
  resource: GrowthResource;
  unit: Unit;
  kind: "request" | "usage";
  present: number | null;
  capacity: number | null;
  per_group: number | null;
  cases: CaseResult[];
}

export interface ScenarioResult {
  cluster_id: string;
  dataset: DatasetRef | null;
  origin: string | null;
  stale: boolean | null;
  horizon_days: number;
  lead_days: number;
  threshold_pct: number;
  reserve_pct: number;
  days_per_month: number;
  resources: ResourceResult[];
  first_bottleneck: Partial<Record<CaseName, string | null>>;
  fit: {
    by_resource: Record<string, number | null>;
    groups: number | null;
    limited_by: string | null;
    conditional: boolean;
  };
}

export interface PoolAddresses {
  cidrs: string[];
  ranges: string[];
  excluded: string[];
  reserved: string[];
  other_systems: string[];
  valid_from: string | null;
}

export interface PoolInput {
  name: string;
  network_zone: string | null;
  description: string | null;
  enabled: boolean;
  clusters: string[];
  planning_pct: number;
  reserve_pct: number;
  lead_days: number;
  alarm_pcts: number[];
  manual_rate_per_day: number | null;
  addresses: PoolAddresses;
}

export interface PoolVersion extends Omit<PoolAddresses, "valid_from"> {
  id: number;
  valid_from: string;
  family: number;
  created_by: string | null;
  /** Text: an IPv6 pool can be larger than a number keeps exactly. */
  capacity: string;
}

export interface Pool extends Omit<PoolInput, "addresses"> {
  id: number;
  synthetic: boolean;
  versions: PoolVersion[];
  snapshots: number;
  updated_at: string;
}

export interface SnapshotInput {
  cluster_id: string;
  taken_at: string;
  complete: boolean;
  requested: string[];
  assigned: Record<string, string>;
  note: string | null;
}

export interface Snapshot {
  id: number;
  cluster_id: string;
  taken_at: string;
  source: "manual" | "csv" | "collector";
  complete: boolean;
  requested: number;
  assigned: number;
  note: string | null;
  created_by: string | null;
}

export interface RateCase {
  name: "direct" | "groups";
  net_per_day: number | null;
  source: "snapshots" | "manual" | "groups" | "none";
  crossings: LimitCrossing[];
  planning: Planning;
}

export interface PoolForecast {
  pool: Pool;
  origin: string | null;
  age_days: number | null;
  occupancy: {
    capacity: string;
    occupied: number;
    free: string;
    requested: number;
    assigned: number;
    requested_not_assigned: number;
    status_only: number;
    outside: string[];
  } | null;
  flow: {
    given: number;
    returned: number;
    days: number;
    pairs: number;
    net_per_day: number | null;
  };
  capacity_changes: [number, string][];
  cases: RateCase[];
  clusters_without_snapshot: string[];
}

export interface PoolComparison {
  new_groups_per_month?: number;
  ips_per_new_group?: number;
  existing_groups_ips_per_month?: number;
  reclaimed_per_month?: number;
}

/** Remaining group capacity (ADR 017). */
export type CapacityKind = "request" | "usage" | "limit";
export type CapacityResource = "cpu" | "memory" | "pods";

export interface CapacityProfile {
  kind: CapacityKind;
  resource: CapacityResource;
  mean: number | null;
  groups: number;
  samples: number;
  coverage: number | null;
}

export interface CapacityResourceResult {
  resource: CapacityResource;
  unit: "cores" | "bytes" | "count";
  allocatable: number | null;
  budget: number | null;
  load: number | null;
  average: number | null;
  extra: number | null;
  remaining: number | null;
  fits: number | null;
  problem: string | null;
}

export interface CapacityScenario {
  kind: CapacityKind;
  groups: number | null;
  namespaces: number | null;
  limited_by: CapacityResource[];
  resources: CapacityResourceResult[];
  problems: string[];
}

export interface RemainingView {
  cluster_id: string;
  dataset: DatasetRef | null;
  partial: boolean;
  calculated_at: string;
  data_hour: string | null;
  maturity_days: number;
  window_days: number;
  safety_pct: number;
  period_start: string | null;
  period_end: string | null;
  used_days: number | null;
  mature: number;
  young: number;
  unknown: number;
  namespaces_per_group: number | null;
  young_groups: { name: string; opened: string; age_days: number; namespaces: number }[];
  unknown_groups: string[];
  without_limits: number;
  profile: CapacityProfile[];
  scenarios: CapacityScenario[];
  problems: string[];
}

export interface RemainingParams {
  maturity_days: number;
  window_days: number;
  safety_pct: number;
}
