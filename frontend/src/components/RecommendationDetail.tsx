import { ArrowLeft } from "lucide-react";
import { useState } from "react";
import { useContainerUsage, useRecommendation } from "../hooks/useOptimization";
import { plural, t } from "../i18n";
import type {
  Advice,
  OptimizationResource,
  RecommendationDetail as Detail,
  UsageStatistics,
} from "../types/api";
import {
  formatCores,
  formatCount,
  formatCoverage,
  formatInterval,
  formatPercent,
  formatTime,
} from "../utils/format";
import {
  changes,
  FLAGS,
  gainText,
  reasonText,
  RESOURCE_NAMES,
  RESOURCES,
  usageLines,
} from "../utils/optimization";
import { LinePanel } from "./LinePanel";
import { Panel } from "./Page";
import { QueryView } from "./QueryState";
import { DecisionLabel, RiskLabel } from "./RecommendationTable";
import { Button, Facts, RowHeader, SourceLabel, Table } from "./ui";

const STATISTICS: [keyof UsageStatistics, string][] = [
  ["mean", t("Average")],
  ["minimum", t("Lowest")],
  ["p50", t("Median")],
  ["p75", "P75"],
  ["p90", "P90"],
  ["p95", "P95"],
  ["p99", "P99"],
  ["maximum", t("Highest")],
  ["deviation", t("Standard deviation")],
  ["startup", t("Highest around a restart")],
];

function AdvicePanel({ resource, advice }: { resource: OptimizationResource; advice: Advice }) {
  const { label, format } = RESOURCES[resource];
  const { request, recommended, limit, recommended_limit: newLimit, usage } = advice;
  // CPU is judged by its 95th percentile, memory by its highest value.
  const used = resource === "cpu" ? usage?.p95 : usage?.maximum;
  const value = (amount: number | null) => (amount === null ? t("None") : format(amount));
  return (
    <Panel title={label}>
      <div className="space-y-2 px-5 pt-4">
        <p className="flex flex-wrap gap-x-4">
          <DecisionLabel decision={advice.decision} />
          {advice.risk && <RiskLabel risk={advice.risk} />}
        </p>
        <p>{reasonText(resource, advice.reason)}</p>
        {advice.flags.length > 0 && (
          <ul
            aria-label={t("To check, {resource}", { resource: label })}
            className="list-disc space-y-1 pl-5 text-sm text-muted"
          >
            {advice.flags.map((flag) => (
              <li key={flag}>{FLAGS[flag]}</li>
            ))}
          </ul>
        )}
      </div>
      <Facts
        items={[
          [t("Request now"), value(request)],
          [t("Recommended request"), recommended === null ? t("None") : format(recommended)],
          [t("Limit now"), value(limit)],
          [t("Suggested limit"), newLimit === null ? t("Unchanged") : format(newLimit)],
          [
            resource === "cpu" ? t("P95 as share of request") : t("Highest as share of request"),
            request && used !== undefined ? formatPercent((used / request) * 100) : t("Unknown"),
          ],
          [t("Gain, all replicas"), changes(advice) ? gainText(resource, advice.gain) : t("None")],
        ]}
      />
      {newLimit !== null && limit !== null && newLimit < limit && (
        <p className="px-5 pb-4 text-sm text-muted">
          {t(
            "The lower limit is a suggestion only and is left out of the YAML: a container above its memory limit is killed.",
          )}
        </p>
      )}
    </Panel>
  );
}

function YamlPanel({ yaml }: { yaml: string }) {
  const [copied, setCopied] = useState<boolean>();
  return (
    <Panel title={t("Suggested patch")}>
      <div className="space-y-3 p-5">
        <p className="max-w-3xl text-sm text-muted">
          {t(
            "Not applied: OPIP cannot change a cluster. Review it, then put it into your own deployment process. Applying it restarts the pods.",
          )}
        </p>
        <pre
          tabIndex={0}
          aria-label={t("Suggested patch")}
          className="overflow-x-auto rounded border border-line bg-canvas p-4 text-sm"
        >
          {yaml}
        </pre>
        <div className="flex items-center gap-3">
          <Button
            onClick={() => {
              navigator.clipboard.writeText(yaml).then(
                () => {
                  setCopied(true);
                },
                () => {
                  setCopied(false);
                },
              );
            }}
          >
            {t("Copy YAML")}
          </Button>
          <span role="status" className="text-sm text-muted">
            {copied === true && t("Copied")}
            {copied === false && t("The browser refused. Select the text instead.")}
          </span>
        </div>
      </div>
    </Panel>
  );
}

function Charts({ detail }: { detail: Detail }) {
  const query = useContainerUsage(detail.id);
  return (
    <QueryView query={query} label={t("Loading usage")}>
      {(usage) => (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          {RESOURCE_NAMES.map((resource) => {
            const { label, unit } = RESOURCES[resource];
            return (
              <LinePanel
                key={resource}
                title={t("{resource} per replica over time", { resource: label })}
                label={t("{resource} per replica over time. The table of usage has the figures.", {
                  resource: label,
                })}
                note={t(
                  "Each point covers {interval}: the highest value of the busiest replica, and the average of all replicas.",
                  { interval: formatInterval(usage.bucket_seconds) },
                )}
                timestamps={usage.timestamps}
                lines={usageLines(usage, resource, detail[resource])}
                unit={unit}
              />
            );
          })}
        </div>
      )}
    </QueryView>
  );
}

function Content({ detail }: { detail: Detail }) {
  const { run, throttled_mean: throttled, throttled_p95: throttledP95 } = detail;
  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-lg font-semibold break-all">
          {detail.workload_name}, {detail.container}
        </h2>
        <p className="text-muted">
          {run.display_name}, {detail.namespace}, {detail.workload_kind}
        </p>
      </div>
      <div className="grid items-start gap-6 lg:grid-cols-2">
        {RESOURCE_NAMES.map((resource) => (
          <AdvicePanel key={resource} resource={resource} advice={detail[resource]} />
        ))}
      </div>
      <Charts detail={detail} />
      <Panel title={t("Measured usage per replica")}>
        <Table
          label={t("Measured usage per replica")}
          columns={[t("Statistic"), ...RESOURCE_NAMES.map((name) => RESOURCES[name].label)]}
        >
          {STATISTICS.map(([name, label]) => (
            <tr key={name} className="whitespace-nowrap tabular-nums">
              <RowHeader>{label}</RowHeader>
              {RESOURCE_NAMES.map((resource) => {
                const value = detail[resource].usage?.[name] ?? null;
                return (
                  <td key={resource}>
                    {value === null ? t("None") : RESOURCES[resource].format(value)}
                  </td>
                );
              })}
            </tr>
          ))}
        </Table>
        <p className="border-t border-line px-5 py-3 text-sm text-muted">
          {t(
            "Of the busiest replica at each moment, except the average, which is of all replicas.",
          )}
        </p>
      </Panel>
      <Panel title={t("What it is based on")}>
        <Facts
          items={[
            [t("Data source"), <SourceLabel key="source" dataset={run.dataset} />],
            [t("Observed from"), formatTime(run.period_start)],
            [t("Observed until"), formatTime(run.period_end)],
            [
              t("Measured since first seen"),
              plural(Math.floor(detail.days), "{count} day", "{count} days"),
            ],
            [t("Data coverage"), formatCoverage(detail.coverage_pct)],
            [
              t("Replicas on average"),
              detail.autoscaled
                ? t("{count}, changing often", { count: formatCores(detail.replicas) })
                : formatCores(detail.replicas),
            ],
            [t("Restarts"), formatCount(detail.restarts)],
            [t("Killed for lack of memory"), formatCount(detail.oom_kills)],
            [
              t("Time slowed down by the CPU limit"),
              throttled === null || throttledP95 === null
                ? t("Not measured.")
                : t("{mean} on average, {high} at the 95th percentile", {
                    mean: formatPercent(throttled * 100),
                    high: formatPercent(throttledP95 * 100),
                  }),
            ],
            [
              t("Safety margins"),
              t("CPU {cpu}%, memory {memory}%", {
                cpu: run.cpu_margin_pct,
                memory: run.memory_margin_pct,
              }),
            ],
            [t("Calculated"), formatTime(run.created_at)],
          ]}
        />
        <p className="border-t border-line px-5 py-4 text-sm text-muted">
          {t(
            "Metrics do not show everything: a JVM heap size, a Horizontal Pod Autoscaler or a rare month-end load can call for other values. Ask the owner of the workload.",
          )}
        </p>
      </Panel>
      {detail.yaml && <YamlPanel yaml={detail.yaml} />}
    </div>
  );
}

export function RecommendationDetail({ id, onBack }: { id: number; onBack: () => void }) {
  const query = useRecommendation(id);
  return (
    <div className="space-y-4">
      <Button onClick={onBack}>
        <ArrowLeft className="size-4" aria-hidden="true" />
        {t("Back to the list")}
      </Button>
      <QueryView query={query} label={t("Loading recommendation")}>
        {(detail) => <Content detail={detail} />}
      </QueryView>
    </div>
  );
}
