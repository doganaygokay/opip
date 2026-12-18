import { t } from "../i18n";
import type { OptimizationResource, OptimizationSummary, Risk } from "../types/api";
import { formatCount, formatPercent, formatTime } from "../utils/format";
import { DECISIONS, gainText, RESOURCE_NAMES, RESOURCES, RISKS } from "../utils/optimization";
import { Panel } from "./Page";
import { Facts, RowHeader, SourceLabel, Table } from "./ui";

const RISK_ORDER: Risk[] = ["low", "medium", "high"];

interface SummaryProps {
  summary: OptimizationSummary;
}

function ResourcePanel({
  summary,
  resource,
}: SummaryProps & {
  resource: OptimizationResource;
}) {
  const { label, total } = RESOURCES[resource];
  const totals = summary[resource];
  const cluster = summary[`cluster_${resource}_request`];
  const decisions = totals.by_decision;
  return (
    <Panel title={label}>
      <Facts
        items={[
          [t("Requested now"), total(totals.request)],
          [t("Recommended"), total(totals.recommended)],
          [t("Can be freed"), total(totals.freed)],
          [t("Needed in addition"), total(totals.added)],
        ]}
      />
      <div className="space-y-1 border-t border-line px-5 py-4 text-sm tabular-nums">
        <p>
          {RISK_ORDER.map((risk) => `${RISKS[risk]}: ${total(totals.freed_by_risk[risk])}`).join(
            ", ",
          )}
        </p>
        <p className="text-muted">
          {t("Containers")}:{" "}
          {(["reduce", "increase", "keep", "none"] as const)
            .map((decision) => `${DECISIONS[decision]} ${formatCount(decisions[decision])}`)
            .join(", ")}
        </p>
        {cluster !== null && cluster > 0 && (
          <p className="text-muted">
            {t("These containers hold {share} of everything requested in the cluster.", {
              share: formatPercent((totals.request / cluster) * 100),
            })}
          </p>
        )}
      </div>
    </Panel>
  );
}

/** What was analysed and with which settings. */
function Runs({ summary }: SummaryProps) {
  return (
    <ul className="space-y-1 text-sm text-muted tabular-nums">
      {summary.runs.map((run) => (
        <li key={run.id}>
          <SourceLabel dataset={run.dataset} />{" "}
          {t("{cluster}: {from} to {to}, margins CPU {cpu}% and memory {memory}%", {
            cluster: run.display_name,
            from: formatTime(run.period_start),
            to: formatTime(run.period_end),
            cpu: run.cpu_margin_pct,
            memory: run.memory_margin_pct,
          })}
          {run.critical.length > 0 &&
            `, ${t("critical: {names}", { names: run.critical.join(", ") })}`}
          . {t("Calculated {time}.", { time: formatTime(run.created_at) })}
        </li>
      ))}
    </ul>
  );
}

export function SummaryPanels({ summary }: SummaryProps) {
  return (
    <section aria-label={t("Totals")} className="space-y-4">
      <h2 className="text-lg font-semibold">
        {t("{containers} containers in {workloads} workloads", {
          containers: formatCount(summary.containers),
          workloads: formatCount(summary.workloads),
        })}
      </h2>
      <Runs summary={summary} />
      <div className="grid gap-6 lg:grid-cols-2">
        {RESOURCE_NAMES.map((resource) => (
          <ResourcePanel key={resource} summary={summary} resource={resource} />
        ))}
      </div>
      <p className="max-w-3xl text-sm text-muted">
        {t(
          "Totals count all replicas. Freed requests give the scheduler room for other pods. They are neither unused physical CPU nor money saved.",
        )}
      </p>
    </section>
  );
}

interface NamespacesProps extends SummaryProps {
  onSelect: (namespace: string) => void;
}

export function NamespacePanel({ summary, onSelect }: NamespacesProps) {
  if (summary.namespaces.length === 0) return null;
  return (
    <Panel title={t("Namespaces with the most CPU to free")}>
      <Table
        label={t("Namespaces with the most CPU to free")}
        columns={[
          t("Namespace"),
          t("Containers"),
          t("CPU request"),
          t("CPU gain"),
          t("Memory request"),
          t("Memory gain"),
        ]}
      >
        {summary.namespaces.map((item) => (
          <tr
            key={`${item.cluster_id}/${item.namespace}`}
            className="whitespace-nowrap tabular-nums"
          >
            <RowHeader>
              <button
                type="button"
                className="text-left text-observed underline-offset-4 hover:underline"
                onClick={() => {
                  onSelect(item.namespace);
                }}
              >
                {item.namespace}
              </button>
              {summary.runs.length > 1 && (
                <p className="text-sm font-normal text-muted">{item.cluster_id}</p>
              )}
            </RowHeader>
            <td>{formatCount(item.containers)}</td>
            <td>{RESOURCES.cpu.total(item.cpu_request)}</td>
            <td>{gainText("cpu", item.cpu_gain)}</td>
            <td>{RESOURCES.memory.total(item.memory_request)}</td>
            <td>{gainText("memory", item.memory_gain)}</td>
          </tr>
        ))}
      </Table>
      <p className="border-t border-line px-5 py-3 text-sm text-muted">
        {t("A minus means that the namespace needs more than it requests.")}
      </p>
    </Panel>
  );
}
