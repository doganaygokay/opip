import { useMemo, useRef } from "react";
import { useEvents } from "../hooks/useEvents";
import { useChartFilters, useHistory, useNodes } from "../hooks/useHistory";
import type { Cluster, Unit } from "../types/api";
import type { LineSpec } from "../utils/charts";
import { markersWithin } from "../utils/events";
import { ChartFilters } from "./ChartFilters";
import { EventLegend } from "./EventLegend";
import { HistoryChart } from "./HistoryChart";
import { NodeTable } from "./NodeTable";
import { Panel } from "./Page";
import { EmptyState, QueryView } from "./QueryState";
import { Field } from "./ui";
import { t } from "../i18n";

interface ChartDefinition {
  title: string;
  unit: Unit;
  lines: LineSpec[];
}

function capacityLines(capacity: string, warningPct: number, name: string): LineSpec[] {
  return [
    { name, color: "--ink", metric: capacity },
    {
      name: t("Warning at {warning_pct}%", { warning_pct: String(warningPct) }),
      color: "--muted",
      dashed: true,
      metric: capacity,
      factor: warningPct / 100,
    },
  ];
}

/** The same charts for a whole cluster and for one of its nodes. */
function definitions(cluster: Cluster, node: string): ChartDefinition[] {
  const level = node ? "node" : "cluster";
  const charts: ChartDefinition[] = [
    {
      title: "CPU",
      unit: "cores",
      lines: [
        ...capacityLines(`${level}_cpu_allocatable`, cluster.cpu_warning_pct, t("Allocatable")),
        { name: t("Request"), color: "--series-1", metric: `${level}_cpu_request` },
        { name: t("Usage"), color: "--series-2", metric: `${level}_cpu_usage` },
      ],
    },
    {
      title: t("Memory"),
      unit: "bytes",
      lines: [
        ...capacityLines(
          `${level}_memory_allocatable`,
          cluster.memory_warning_pct,
          t("Allocatable"),
        ),
        { name: t("Request"), color: "--series-1", metric: `${level}_memory_request` },
        {
          name: node ? t("Usage") : t("Working set"),
          color: "--series-2",
          metric: node ? "node_memory_usage" : "cluster_memory_working_set",
        },
      ],
    },
    {
      title: t("Pods"),
      unit: "count",
      lines: node
        ? [
            ...capacityLines("node_pods_max", cluster.pod_warning_pct, t("Pod limit")),
            { name: t("Pods"), color: "--series-1", metric: "node_pods" },
          ]
        : [
            ...capacityLines("cluster_pods_max", cluster.pod_warning_pct, t("Pod limit")),
            { name: t("Running"), color: "--series-1", metric: "cluster_pods_running" },
            { name: t("Pending"), color: "--series-2", metric: "cluster_pods_pending" },
          ],
    },
  ];
  if (!node) {
    charts.push({
      title: t("Worker nodes"),
      unit: "count",
      lines: [
        { name: t("In total"), color: "--ink", metric: "cluster_workers_total" },
        { name: t("Ready"), color: "--series-1", metric: "cluster_workers_ready" },
      ],
    });
    charts.push({
      title: t("All nodes"),
      unit: "count",
      lines: [
        { name: t("In total"), color: "--ink", metric: "cluster_nodes_total" },
        { name: t("Ready"), color: "--series-1", metric: "cluster_nodes_ready" },
      ],
    });
  }
  return charts;
}

export function ClusterHistory({ cluster }: { cluster: Cluster }) {
  const filters = useChartFilters();
  const { period, statistic, search, change } = filters;
  const node = search.get("node") ?? "";
  const nodes = useNodes(cluster.cluster_id);
  const top = useRef<HTMLDivElement>(null);
  const charts = useMemo(() => definitions(cluster, node), [cluster, node]);
  const metrics = [
    ...new Set(charts.flatMap(({ lines }) => lines.flatMap(({ metric }) => metric ?? []))),
  ];
  const selection = period && {
    clusterIds: [cluster.cluster_id],
    metrics,
    node: node || undefined,
    ...period,
  };
  const history = useHistory(selection);
  const names = nodes.data?.map((item) => item.node) ?? [];
  const { data: registered } = useEvents(cluster.cluster_id);
  const { start, end } = history.data ?? {};
  // Events describe the whole cluster, so charts of a single node leave them out.
  const events = useMemo(
    () =>
      registered && start && end && !node
        ? markersWithin(
            registered.filter(({ hypothetical }) => !hypothetical),
            start,
            end,
          )
        : undefined,
    [registered, start, end, node],
  );

  return (
    <div ref={top} className="scroll-mt-20 space-y-6">
      <h2 className="text-lg font-semibold">
        {node ? t("History of {node}", { node }) : t("History")}
      </h2>
      <ChartFilters filters={filters} exported={selection}>
        <div className="w-72">
          <Field label={t("Show")}>
            {(props) => (
              <select
                {...props}
                value={node}
                onChange={(event) => {
                  change({ node: event.target.value });
                }}
              >
                <option value="">{t("Whole cluster")}</option>
                {node && !names.includes(node) && <option value={node}>{node}</option>}
                {names.map((name) => (
                  <option key={name} value={name}>
                    {t("Node {name}", { name })}
                  </option>
                ))}
              </select>
            )}
          </Field>
        </div>
      </ChartFilters>
      {events && events.length > 0 && (
        <Panel title={t("Events in this period")}>
          <div className="pt-1 pb-3">
            <EventLegend events={events} />
          </div>
        </Panel>
      )}
      {period && (
        <QueryView query={history} label={t("Loading history")}>
          {(data) => (
            <div
              className={`grid grid-cols-1 gap-6 transition-opacity lg:grid-cols-2 ${history.isPlaceholderData ? "opacity-50" : ""}`}
            >
              {charts.map(({ title, unit, lines }) => (
                <HistoryChart
                  key={title}
                  title={title}
                  history={data}
                  lines={lines}
                  unit={unit}
                  statistic={statistic}
                  events={events}
                />
              ))}
            </div>
          )}
        </QueryView>
      )}
      <Panel title={t("Nodes")}>
        <QueryView query={nodes} label={t("Loading nodes")}>
          {(data) =>
            data.length === 0 ? (
              <EmptyState title={t("No node metrics")}>
                {t("Nodes appear here when node metrics have been imported.")}
              </EmptyState>
            ) : (
              <>
                <p className="px-5 pt-4 text-muted">
                  {t(
                    "Capacity and forecasts count worker nodes only. Control-plane, infra and other nodes are shown for the health of the cluster.",
                  )}
                </p>
                <NodeTable
                  nodes={data}
                  selected={node}
                  onSelect={(name) => {
                    change({ node: name });
                    top.current?.scrollIntoView({ behavior: "smooth" });
                  }}
                />
              </>
            )
          }
        </QueryView>
      </Panel>
    </div>
  );
}
