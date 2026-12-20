import { Link, useLocation, useNavigate, useParams } from "react-router";
import { CapacityMeter, RESOURCES } from "../components/Capacity";
import { ClusterHistory } from "../components/ClusterHistory";
import { Page, Panel } from "../components/Page";
import { QualitySummary } from "../components/Quality";
import { EmptyState, QueryView } from "../components/QueryState";
import { buttonClass, Facts, inputClass, SourceLabel } from "../components/ui";
import { useCluster, useClusters } from "../hooks/useClusters";
import { useQuality, useSummaries } from "../hooks/useData";
import type { Cluster, ClusterSummary } from "../types/api";
import { formatBytes, formatCores, formatCount, formatTime } from "../utils/format";
import { t } from "../i18n";

const cores = (value: number) => t("{value} cores", { value: formatCores(value) });
const METRICS: [label: string, metric: string, format: (value: number) => string][] = [
  [t("CPU usage"), "cluster_cpu_usage", cores],
  [t("CPU limit"), "cluster_cpu_limit", cores],
  [t("Memory working set"), "cluster_memory_working_set", formatBytes],
  [t("Memory limit"), "cluster_memory_limit", formatBytes],
  [t("Workers ready"), "cluster_workers_ready", formatCount],
  [t("Workers in total"), "cluster_workers_total", formatCount],
  [t("All nodes ready"), "cluster_nodes_ready", formatCount],
  [t("All nodes in total"), "cluster_nodes_total", formatCount],
  [t("Pending pods"), "cluster_pods_pending", formatCount],
  [t("Namespaces"), "cluster_namespaces", formatCount],
];

function LatestValues({ summary }: { summary: ClusterSummary }) {
  return (
    <>
      <div className="grid gap-6 p-5 sm:grid-cols-3">
        {RESOURCES.map((resource) => (
          <div key={resource.name}>
            <h3 className="mb-1 text-sm text-muted">{resource.name}</h3>
            <CapacityMeter summary={summary} resource={resource} />
          </div>
        ))}
      </div>
      <div className="border-t border-line">
        <Facts
          items={METRICS.map(([label, metric, format]) => {
            const value = summary.values[metric];
            return [label, value === undefined ? t("No data") : format(value)];
          })}
        />
      </div>
    </>
  );
}

function Details({ cluster }: { cluster: Cluster }) {
  const summaries = useSummaries();
  const quality = useQuality(cluster.cluster_id);
  return (
    <>
      <Panel>
        <Facts
          items={[
            [t("Data source"), <SourceLabel key="source" dataset={cluster.active_dataset} />],
            [t("Dataset"), cluster.active_dataset?.name ?? t("None")],
            [t("Environment"), cluster.environment],
            [t("Network zone"), cluster.network_zone ?? t("Not set")],
            ["OpenShift", cluster.openshift_version ?? t("Not set")],
            [t("Group"), cluster.group?.name ?? t("None")],
            [t("Time zone"), cluster.timezone],
            [t("Status"), cluster.enabled ? t("Enabled") : t("Disabled")],
          ]}
        />
      </Panel>
      <QueryView query={summaries} label={t("Loading latest values")}>
        {(all) => {
          const summary = all.find(({ cluster_id }) => cluster_id === cluster.cluster_id);
          if (!summary?.timestamp) {
            return (
              <Panel title={t("Latest values")}>
                <EmptyState title={t("No data yet")}>
                  {t("Values appear here after the first import.")}
                </EmptyState>
              </Panel>
            );
          }
          return (
            <Panel
              title={t("Latest values, {timestamp}", { timestamp: formatTime(summary.timestamp) })}
            >
              <LatestValues summary={summary} />
            </Panel>
          );
        }}
      </QueryView>
      {cluster.active_dataset && <ClusterHistory key={cluster.cluster_id} cluster={cluster} />}
      <QueryView query={quality} label={t("Loading data quality")}>
        {(results) =>
          results.map((item) => (
            <QualitySummary key={item.cluster_id} quality={item} title={t("Data quality")} />
          ))
        }
      </QueryView>
    </>
  );
}

/** Keeps the period and other filters, except the node, which belongs to one cluster. */
function ClusterSwitcher({ id }: { id: string }) {
  const navigate = useNavigate();
  const { search: current } = useLocation();
  const { data } = useClusters();
  if (!data || data.items.length < 2) return null;
  return (
    <select
      aria-label={t("Switch cluster")}
      className={`${inputClass} max-w-full sm:w-64`}
      value={id}
      onChange={(event) => {
        const search = new URLSearchParams(current);
        search.delete("node");
        void navigate({ pathname: `/clusters/${event.target.value}`, search: search.toString() });
      }}
    >
      {data.items.map(({ cluster_id, display_name }) => (
        <option key={cluster_id} value={cluster_id}>
          {display_name}
        </option>
      ))}
    </select>
  );
}

export function ClusterDetailsPage() {
  const { id = "" } = useParams();
  const query = useCluster(id);
  return (
    <Page
      title={query.data?.display_name ?? id}
      description={query.data?.description ?? t("Cluster {id}", { id })}
      actions={
        <div className="flex flex-wrap gap-3">
          <ClusterSwitcher id={id} />
          <Link to={`/forecast?cluster=${id}`} className={buttonClass()}>
            {t("Forecast")}
          </Link>
          <Link to={`/settings/clusters/${id}`} className={buttonClass()}>
            {t("Edit cluster")}
          </Link>
        </div>
      }
    >
      <div className="space-y-6">
        <QueryView query={query} label={t("Loading cluster")}>
          {(cluster) => <Details cluster={cluster} />}
        </QueryView>
      </div>
    </Page>
  );
}
