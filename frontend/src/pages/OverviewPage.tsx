import { Link } from "react-router";
import { CapacityTable, isAboveWarning, RESOURCES, StatTile } from "../components/Capacity";
import { ChartFilters } from "../components/ChartFilters";
import { HistoryChart } from "../components/HistoryChart";
import { Page, Panel } from "../components/Page";
import { EmptyState, QueryView } from "../components/QueryState";
import { SystemStatusPanel } from "../components/SystemStatusPanel";
import { buttonClass, SyntheticBadge } from "../components/ui";
import { useSummaries } from "../hooks/useData";
import { useChartFilters, useHistory } from "../hooks/useHistory";
import type { ClusterSummary } from "../types/api";
import type { LineSpec } from "../utils/charts";
import { COMPARED_MAX, comparisonLines } from "../utils/comparison";
import { formatBytes, formatCores, formatCount } from "../utils/format";
import { Rich } from "../components/Rich";
import { t } from "../i18n";

type TotalDefinition = [label: string, metric: string, format: (value: number) => string];

const TOTALS: TotalDefinition[] = [
  [t("Worker nodes"), "cluster_workers_total", formatCount],
  [
    t("CPU allocatable"),
    "cluster_cpu_allocatable",
    (value) => t("{value} cores", { value: formatCores(value) }),
  ],
  [
    t("CPU request"),
    "cluster_cpu_request",
    (value) => t("{value} cores", { value: formatCores(value) }),
  ],
  [t("Running pods"), "cluster_pods_running", formatCount],
  [t("Memory allocatable"), "cluster_memory_allocatable", formatBytes],
  [t("Memory request"), "cluster_memory_request", formatBytes],
];

function Total({ summaries, total }: { summaries: ClusterSummary[]; total: TotalDefinition }) {
  const [label, metric, format] = total;
  const measured = summaries.flatMap(({ values }) => values[metric] ?? []);
  const partial = measured.length > 0 && measured.length < summaries.length;
  return (
    <StatTile
      label={label}
      value={
        measured.length > 0 ? format(measured.reduce((sum, value) => sum + value, 0)) : t("No data")
      }
      note={
        partial &&
        t("From {length} of {length2} clusters", {
          length: String(measured.length),
          length2: String(summaries.length),
        })
      }
    />
  );
}

/** Real and synthetic clusters are never added together. */
function Fleet({ summaries, synthetic }: { summaries: ClusterSummary[]; synthetic: boolean }) {
  if (summaries.length === 0) return null;
  const title = synthetic ? t("Synthetic clusters") : t("Real clusters");
  return (
    <section aria-label={title} className="space-y-4">
      <h2 className="flex items-center gap-3 text-lg font-semibold">
        {title} {synthetic && <SyntheticBadge />}
      </h2>
      <div className="grid grid-cols-2 gap-px overflow-hidden rounded-md border border-line bg-line lg:grid-cols-4">
        <StatTile label={t("Clusters with data")} value={formatCount(summaries.length)} />
        {TOTALS.map((total) => (
          <Total key={total[0]} summaries={summaries} total={total} />
        ))}
        <StatTile
          label={t("Above a warning threshold")}
          value={formatCount(summaries.filter(isAboveWarning).length)}
          note={t("CPU, memory or pods")}
        />
      </div>
      <Panel>
        <CapacityTable label={title} summaries={summaries} />
      </Panel>
    </section>
  );
}

type Filters = ReturnType<typeof useChartFilters>;

/** Share of capacity over time, one line per cluster. */
function FleetHistory({ summaries, filters }: { summaries: ClusterSummary[]; filters: Filters }) {
  const { period, statistic } = filters;
  const shown = summaries.slice(0, COMPARED_MAX);
  const charts = RESOURCES.map(({ name, used, capacity, warning }) => {
    const metric = `${used}/${capacity}`;
    const lines: LineSpec[] = comparisonLines(shown, shown, metric);
    const thresholds = new Set(shown.map((summary) => summary[warning]));
    const [threshold] = thresholds;
    // One line only makes sense when every cluster has the same threshold.
    if (thresholds.size === 1 && threshold !== undefined) {
      lines.push({
        name: t("Warning at {threshold}%", { threshold: String(threshold) }),
        color: "--muted",
        dashed: true,
        constant: threshold / 100,
      });
    }
    return { title: t("{name}, % of capacity", { name }), metric, lines };
  });
  const history = useHistory(
    period && shown.length > 0
      ? {
          clusterIds: shown.map(({ cluster_id }) => cluster_id),
          metrics: charts.map(({ metric }) => metric),
          ...period,
        }
      : null,
  );
  if (!period || shown.length === 0) return null;
  return (
    <div className="space-y-4">
      {summaries.length > shown.length && (
        <p className="text-sm text-muted">
          <Rich
            text={t(
              "Showing the first {shown} of {total} clusters. Choose others under <a>compare clusters</a>.",
              { shown: shown.length, total: summaries.length },
            )}
          >
            {(marked) => (
              <Link to="/clusters/_compare" className="text-observed underline underline-offset-4">
                {marked}
              </Link>
            )}
          </Rich>
        </p>
      )}
      <QueryView query={history} label={t("Loading history")}>
        {(data) => (
          <div
            className={`grid grid-cols-1 gap-6 transition-opacity lg:grid-cols-2 ${history.isPlaceholderData ? "opacity-50" : ""}`}
          >
            {charts.map(({ title, lines }) => (
              <HistoryChart
                key={title}
                title={title}
                history={data}
                lines={lines}
                unit="ratio"
                statistic={statistic}
              />
            ))}
          </div>
        )}
      </QueryView>
    </div>
  );
}

function NothingYet() {
  return (
    <Panel title={t("Clusters")}>
      <EmptyState title={t("No cluster has data yet")}>
        {t("Generate synthetic history to try OPIP, or add a cluster that reads collected files.")}
      </EmptyState>
      <div className="flex flex-wrap gap-3 px-5 pb-5 sm:pl-15">
        <Link to="/synthetic" className={buttonClass("primary")}>
          {t("Generate synthetic data")}
        </Link>
        <Link to="/settings/clusters/_new" className={buttonClass()}>
          {t("Add a cluster")}
        </Link>
      </div>
    </Panel>
  );
}

export function OverviewPage() {
  const query = useSummaries();
  const filters = useChartFilters();
  return (
    <Page
      title={t("Overview")}
      description={t("The latest measured capacity and demand of your OpenShift clusters.")}
    >
      <div className="space-y-8">
        <QueryView query={query} label={t("Loading clusters")}>
          {(summaries) => {
            const shown = summaries.filter(({ enabled, dataset }) => enabled && dataset);
            if (shown.length === 0) return <NothingYet />;
            const of = (kind: string) => shown.filter(({ dataset }) => dataset?.kind === kind);
            return (
              <>
                <Fleet summaries={of("real")} synthetic={false} />
                <Fleet summaries={of("synthetic")} synthetic />
                <section aria-label={t("History")} className="space-y-6">
                  <h2 className="text-lg font-semibold">{t("History")}</h2>
                  <ChartFilters filters={filters} />
                  <FleetHistory summaries={of("real")} filters={filters} />
                  <FleetHistory summaries={of("synthetic")} filters={filters} />
                </section>
              </>
            );
          }}
        </QueryView>
        <SystemStatusPanel />
      </div>
    </Page>
  );
}
