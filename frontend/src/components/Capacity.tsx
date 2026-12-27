import { TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router";
import type { ClusterSummary } from "../types/api";
import { formatBytes, formatCores, formatCount, formatPercent, formatTime } from "../utils/format";
import {
  GroupRemainingRow,
  RemainingCell,
  RemainingHeader,
  RemainingSection,
  useRemainingSettings,
} from "./RemainingCapacity";
import { RowHeader, SourceLabel, Table } from "./ui";
import { useCan } from "../hooks/useAccess";
import { t } from "../i18n";

export interface Resource {
  name: string;
  used: string;
  capacity: string;
  warning: "cpu_warning_pct" | "memory_warning_pct" | "pod_warning_pct";
  format: (value: number) => string;
}

/** Requests decide whether new pods can be scheduled, so capacity is compared with requests. */
export const RESOURCES: [Resource, Resource, Resource] = [
  {
    name: t("CPU request"),
    used: "cluster_cpu_request",
    capacity: "cluster_cpu_allocatable",
    warning: "cpu_warning_pct",
    format: (value) => t("{value} cores", { value: formatCores(value) }),
  },
  {
    name: t("Memory request"),
    used: "cluster_memory_request",
    capacity: "cluster_memory_allocatable",
    warning: "memory_warning_pct",
    format: formatBytes,
  },
  {
    name: t("Running pods"),
    used: "cluster_pods_running",
    capacity: "cluster_pods_max",
    warning: "pod_warning_pct",
    format: formatCount,
  },
];

/** Share of capacity in percent, or null when either measurement is missing. */
export function share(summary: ClusterSummary, { used, capacity }: Resource): number | null {
  const part = summary.values[used];
  const total = summary.values[capacity];
  return part === undefined || !total ? null : (part / total) * 100;
}

export const isAboveWarning = (summary: ClusterSummary) =>
  RESOURCES.some((resource) => (share(summary, resource) ?? 0) >= summary[resource.warning]);

interface MeterProps {
  summary: ClusterSummary;
  resource: Resource;
}

export function CapacityMeter({ summary, resource }: MeterProps) {
  const percent = share(summary, resource);
  const { format } = resource;
  const used = summary.values[resource.used];
  if (used === undefined) return <span className="text-muted">{t("No data")}</span>;
  if (percent === null) {
    return (
      <span className="text-muted tabular-nums">
        {t("{used}, capacity not measured", { used: format(used) })}
      </span>
    );
  }
  const threshold = summary[resource.warning];
  const high = percent >= threshold;
  return (
    <div className="min-w-44">
      <p className="flex items-center gap-1.5 tabular-nums">
        <span className="font-medium">{formatPercent(percent)}</span>
        {high && (
          <span className="inline-flex items-center gap-1 font-medium text-bad">
            <TriangleAlert className="size-3.5" aria-hidden="true" />
            {percent > 100
              ? t("Over capacity")
              : t("Above {threshold}%", { threshold: String(threshold) })}
          </span>
        )}
      </p>
      <div
        role="meter"
        aria-label={t("{name} of {display_name}, warning at {threshold}%", {
          name: resource.name,
          display_name: summary.display_name,
          threshold: String(threshold),
        })}
        aria-valuenow={Math.min(Math.round(percent), 100)}
        aria-valuetext={formatPercent(percent)}
        className="relative my-1.5 h-2 rounded-sm bg-observed/20"
      >
        <div
          className="h-full rounded-sm bg-observed"
          style={{ width: `${String(Math.min(percent, 100))}%` }}
        />
        <span
          title={t("Warning threshold {threshold}%", { threshold: String(threshold) })}
          className="absolute -top-0.5 h-3 w-0.5 -translate-x-1/2 bg-ink ring-1 ring-surface"
          style={{ left: `${String(threshold)}%` }}
        />
      </div>
      <p className="text-muted tabular-nums">
        {t("{used} of {value}", {
          used: format(used),
          value: format(summary.values[resource.capacity] ?? 0),
        })}
      </p>
    </div>
  );
}

/** `remaining`: adds how many more application groups fit (ADR 017), for those who may see it. */
export function CapacityTable({
  label,
  summaries,
  remaining = false,
}: {
  label: string;
  summaries: ClusterSummary[];
  remaining?: boolean;
}) {
  const can = useCan();
  const settings = useRemainingSettings();
  const shown = remaining && can("growth.view") && can("forecasts.view");
  const withData = summaries.filter((summary) => summary.dataset !== null);
  const chosen =
    withData.find((summary) => summary.cluster_id === settings.selected) ?? withData[0];
  return (
    <>
      <Table
        label={label}
        columns={[
          t("Cluster"),
          ...RESOURCES.map((resource) => resource.name),
          t("Latest data"),
          ...(shown ? [<RemainingHeader key="remaining" settings={settings} />] : []),
        ]}
      >
        {summaries.map((summary) => (
          <tr key={summary.cluster_id} className="align-top">
            <RowHeader>
              <Link
                to={`/clusters/${summary.cluster_id}`}
                className="text-observed underline-offset-4 hover:underline"
              >
                {summary.display_name}
              </Link>
              <p className="mt-1 text-sm font-normal text-muted">
                {summary.environment}
                {!summary.enabled && `, ${t("disabled")}`}
              </p>
            </RowHeader>
            {RESOURCES.map((resource) => (
              <td key={resource.name}>
                <CapacityMeter summary={summary} resource={resource} />
              </td>
            ))}
            <td className="whitespace-nowrap">
              <SourceLabel dataset={summary.dataset} />
              {summary.timestamp && (
                <p className="mt-1 text-muted tabular-nums">{formatTime(summary.timestamp)}</p>
              )}
              {summary.stale && (
                <p className="mt-1 flex items-center gap-1 font-medium text-bad">
                  <TriangleAlert className="size-3.5" aria-hidden="true" />
                  {t("Stale")}
                </p>
              )}
            </td>
            {shown && (
              <td>
                <RemainingCell
                  summary={summary}
                  settings={settings}
                  active={summary.cluster_id === chosen?.cluster_id}
                />
              </td>
            )}
          </tr>
        ))}
        {shown && summaries.length > 1 && (
          <GroupRemainingRow
            summaries={summaries}
            settings={settings}
            columns={RESOURCES.length + 3}
          />
        )}
      </Table>
      {shown && <RemainingSection summaries={summaries} settings={settings} />}
    </>
  );
}

export function StatTile({
  label,
  value,
  note,
}: {
  label: string;
  value: string;
  note?: ReactNode;
}) {
  return (
    <div className="bg-surface px-5 py-4">
      <p className="text-sm text-muted">{label}</p>
      <p className="mt-1 text-2xl font-semibold">{value}</p>
      {note && <p className="mt-0.5 text-sm text-muted">{note}</p>}
    </div>
  );
}
