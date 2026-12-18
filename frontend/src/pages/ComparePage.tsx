import { Link } from "react-router";
import { ChartFilters } from "../components/ChartFilters";
import { HistoryChart } from "../components/HistoryChart";
import { Page, Panel } from "../components/Page";
import { EmptyState, QueryView } from "../components/QueryState";
import { buttonClass, Field, SyntheticBadge } from "../components/ui";
import { useClusters } from "../hooks/useClusters";
import { useChartFilters, useHistory } from "../hooks/useHistory";
import type { Cluster, Unit } from "../types/api";
import { COMPARED_MAX, comparisonLines } from "../utils/comparison";
import { t } from "../i18n";

interface ComparedMetric {
  id: string;
  label: string;
  metric: string;
  unit: Unit;
}

const METRICS: [ComparedMetric, ...ComparedMetric[]] = [
  {
    id: "cpu-request-share",
    label: t("CPU request, % of allocatable"),
    metric: "cluster_cpu_request/cluster_cpu_allocatable",
    unit: "ratio",
  },
  {
    id: "cpu-usage-share",
    label: t("CPU usage, % of allocatable"),
    metric: "cluster_cpu_usage/cluster_cpu_allocatable",
    unit: "ratio",
  },
  {
    id: "memory-request-share",
    label: t("Memory request, % of allocatable"),
    metric: "cluster_memory_request/cluster_memory_allocatable",
    unit: "ratio",
  },
  {
    id: "memory-usage-share",
    label: t("Memory working set, % of allocatable"),
    metric: "cluster_memory_working_set/cluster_memory_allocatable",
    unit: "ratio",
  },
  {
    id: "pods-share",
    label: t("Running pods, % of limit"),
    metric: "cluster_pods_running/cluster_pods_max",
    unit: "ratio",
  },
  {
    id: "cpu-request",
    label: t("CPU request"),
    metric: "cluster_cpu_request",
    unit: "cores",
  },
  {
    id: "cpu-usage",
    label: t("CPU usage"),
    metric: "cluster_cpu_usage",
    unit: "cores",
  },
  {
    id: "memory-request",
    label: t("Memory request"),
    metric: "cluster_memory_request",
    unit: "bytes",
  },
  {
    id: "memory-usage",
    label: t("Memory working set"),
    metric: "cluster_memory_working_set",
    unit: "bytes",
  },
  {
    id: "pods",
    label: t("Running pods"),
    metric: "cluster_pods_running",
    unit: "count",
  },
];

/** The first active-active group with data, otherwise the first clusters of one kind. */
function defaultSelection(clusters: Cluster[]): string[] {
  for (const { group, active_dataset } of clusters) {
    const members = clusters.filter(
      (item) =>
        group && item.group?.id === group.id && item.active_dataset?.kind === active_dataset?.kind,
    );
    if (members.length > 1) return members.map(({ cluster_id }) => cluster_id);
  }
  const kind = clusters[0]?.active_dataset?.kind;
  return clusters
    .filter(({ active_dataset }) => active_dataset?.kind === kind)
    .map(({ cluster_id }) => cluster_id);
}

function Comparison({ clusters }: { clusters: Cluster[] }) {
  const filters = useChartFilters();
  const { period, statistic, search, change } = filters;
  const requested = search.get("clusters")?.split(",") ?? defaultSelection(clusters);
  const chosen = clusters
    .filter(({ cluster_id }) => requested.includes(cluster_id))
    .slice(0, COMPARED_MAX);
  // An address can name both kinds; the first one decides, they are never combined.
  const kind = chosen[0]?.active_dataset?.kind;
  const selected = chosen.filter(({ active_dataset }) => active_dataset?.kind === kind);
  const ids = selected.map(({ cluster_id }) => cluster_id);
  const metric = METRICS.find(({ id }) => id === search.get("metric")) ?? METRICS[0];

  const selection =
    period && ids.length > 0 ? { clusterIds: ids, metrics: [metric.metric], ...period } : null;
  const history = useHistory(selection);
  const lines = comparisonLines(selected, clusters, metric.metric);

  const toggle = (id: string) => {
    const next = ids.includes(id) ? ids.filter((item) => item !== id) : [...ids, id];
    change({ clusters: next.join(",") || "none" });
  };

  return (
    <div className="space-y-6">
      <fieldset className="rounded-md border border-line bg-surface px-5 pt-2 pb-4">
        <legend className="px-1 text-sm font-medium">
          {t("Clusters, at most {max}", {
            max: COMPARED_MAX,
          })}
        </legend>
        <div className="flex flex-wrap gap-x-6 gap-y-3">
          {clusters.map(({ cluster_id, display_name, active_dataset }) => {
            const checked = ids.includes(cluster_id);
            const otherKind = ids.length > 0 && active_dataset?.kind !== kind;
            return (
              <label
                key={cluster_id}
                title={otherKind ? t("Real and synthetic clusters cannot be combined") : undefined}
                className={`flex items-center gap-2 ${otherKind ? "opacity-50" : ""}`}
              >
                <input
                  type="checkbox"
                  className="accent-observed"
                  checked={checked}
                  disabled={!checked && (otherKind || ids.length >= COMPARED_MAX)}
                  onChange={() => {
                    toggle(cluster_id);
                  }}
                />
                {display_name}
                {active_dataset?.kind === "synthetic" && <SyntheticBadge />}
              </label>
            );
          })}
        </div>
      </fieldset>
      <ChartFilters
        filters={filters}
        exported={selection && { ...selection, metrics: metric.metric.split("/") }}
      >
        <div className="w-72">
          <Field label={t("Metric")}>
            {(props) => (
              <select
                {...props}
                value={metric.id}
                onChange={(event) => {
                  change({ metric: event.target.value });
                }}
              >
                {METRICS.map(({ id, label }) => (
                  <option key={id} value={id}>
                    {label}
                  </option>
                ))}
              </select>
            )}
          </Field>
        </div>
      </ChartFilters>
      {ids.length === 0 && (
        <Panel>
          <EmptyState title={t("No cluster chosen")}>
            {t("Choose at least one cluster above.")}
          </EmptyState>
        </Panel>
      )}
      {selection && (
        <QueryView query={history} label={t("Loading history")}>
          {(data) => (
            <div
              className={`space-y-6 transition-opacity ${history.isPlaceholderData ? "opacity-50" : ""}`}
            >
              <HistoryChart
                title={metric.label}
                history={data}
                lines={lines}
                unit={metric.unit}
                statistic={statistic}
              />
              {metric.unit !== "ratio" && ids.length > 1 && (
                <HistoryChart
                  title={t("{label}, distribution between the clusters", { label: metric.label })}
                  history={data}
                  lines={lines}
                  unit={metric.unit}
                  statistic="average"
                  shares
                />
              )}
            </div>
          )}
        </QueryView>
      )}
    </div>
  );
}

export function ComparePage() {
  const query = useClusters();
  return (
    <Page
      title={t("Compare clusters")}
      description={t(
        "One metric of several clusters over time, for example both halves of an active-active group.",
      )}
      actions={
        <Link to="/clusters" className={buttonClass()}>
          {t("All clusters")}
        </Link>
      }
    >
      <QueryView query={query} label={t("Loading clusters")}>
        {({ items }) => {
          const withData = items.filter(({ active_dataset }) => active_dataset);
          return withData.length === 0 ? (
            <Panel>
              <EmptyState title={t("No cluster has data yet")}>
                {t("Generate synthetic data or import collected files first.")}
              </EmptyState>
            </Panel>
          ) : (
            <Comparison clusters={withData} />
          );
        }}
      </QueryView>
    </Page>
  );
}
