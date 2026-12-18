import { ArrowDown, ArrowUp, CircleHelp, Equal, TriangleAlert } from "lucide-react";
import { useRecommendations } from "../hooks/useOptimization";
import { plural, t } from "../i18n";
import { api } from "../services/api";
import type {
  Decision,
  OptimizationFilters,
  OptimizationResource,
  Recommendation,
  Risk,
} from "../types/api";
import { formatCores, formatCount, formatCoverage } from "../utils/format";
import {
  changes,
  DECISIONS,
  flagsOf,
  gainText,
  RESOURCE_NAMES,
  RESOURCES,
  RISKS,
} from "../utils/optimization";
import { Panel } from "./Page";
import { EmptyState, QueryView } from "./QueryState";
import { Button, buttonClass, RowHeader, Table } from "./ui";

export const PAGE_SIZE = 25;

const ICONS = { reduce: ArrowDown, increase: ArrowUp, keep: Equal, none: CircleHelp };

/** An icon and a word: the decision never depends on colour. */
export function DecisionLabel({ decision }: { decision: Decision }) {
  const Icon = ICONS[decision];
  return (
    <span className="inline-flex items-center gap-1 font-medium">
      <Icon className="size-3.5" aria-hidden="true" />
      {DECISIONS[decision]}
    </span>
  );
}

export function RiskLabel({ risk }: { risk: Risk }) {
  return (
    <span
      className={`inline-flex items-center gap-1 ${risk === "high" ? "font-medium text-bad" : "text-muted"}`}
    >
      {risk === "high" && <TriangleAlert className="size-3.5" aria-hidden="true" />}
      {RISKS[risk]}
    </span>
  );
}

function AdviceCell({ item, resource }: { item: Recommendation; resource: OptimizationResource }) {
  const advice = item[resource];
  const { format } = RESOURCES[resource];
  const now = advice.request === null ? t("No request") : format(advice.request);
  return (
    <td className="whitespace-nowrap">
      <DecisionLabel decision={advice.decision} />
      <p>
        {changes(advice) && advice.recommended !== null
          ? t("{from} to {to}", { from: now, to: format(advice.recommended) })
          : now}
      </p>
      {changes(advice) && (
        <p className="text-muted">
          {t("{gain} in total", { gain: gainText(resource, advice.gain) })}
        </p>
      )}
      {advice.risk && <RiskLabel risk={advice.risk} />}
    </td>
  );
}

interface RecommendationTableProps {
  filters: OptimizationFilters;
  filtered: boolean;
  severalClusters: boolean;
  offset: number;
  onOffset: (offset: number) => void;
  onSelect: (id: number) => void;
}

export function RecommendationTable({
  filters,
  filtered,
  severalClusters,
  offset,
  onOffset,
  onSelect,
}: RecommendationTableProps) {
  const query = useRecommendations(filters, PAGE_SIZE, offset);
  return (
    <Panel title={t("Recommendations per container")}>
      <QueryView query={query} label={t("Loading recommendations")}>
        {({ items, total }) =>
          items.length === 0 ? (
            <EmptyState title={t("No container matches")}>
              {filtered
                ? t("Choose other filters to see more containers.")
                : t("The analysis found no containers.")}
            </EmptyState>
          ) : (
            <div className={query.isPlaceholderData ? "opacity-50" : undefined}>
              <Table
                label={t("Recommendations per container")}
                columns={[
                  t("Container"),
                  t("CPU per replica"),
                  t("Memory per replica"),
                  t("Replicas"),
                  t("Data"),
                ]}
              >
                {items.map((item) => {
                  const flags = flagsOf(item).length;
                  return (
                    <tr key={item.id} className="align-top tabular-nums">
                      <RowHeader>
                        <button
                          type="button"
                          className="text-left break-all text-observed underline-offset-4 hover:underline"
                          onClick={() => {
                            onSelect(item.id);
                          }}
                        >
                          {item.workload_name}
                          <span className="sr-only">, </span>
                          <span className="block font-normal">{item.container}</span>
                        </button>
                        <p className="font-normal break-all text-muted">
                          {severalClusters && `${item.cluster_id}, `}
                          {item.namespace}, {item.workload_kind}
                        </p>
                      </RowHeader>
                      {RESOURCE_NAMES.map((resource) => (
                        <AdviceCell key={resource} item={item} resource={resource} />
                      ))}
                      <td>{formatCores(item.replicas)}</td>
                      <td className="whitespace-nowrap">
                        {t("{coverage} of {days}", {
                          coverage: formatCoverage(item.coverage_pct),
                          days: plural(Math.floor(item.days), "{count} day", "{count} days"),
                        })}
                        {flags > 0 && (
                          <p className="text-muted">
                            {plural(flags, "{count} thing to check", "{count} things to check")}
                          </p>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </Table>
              <div className="flex flex-wrap items-center justify-between gap-4 border-t border-line px-5 py-3 text-sm">
                <span className="text-muted tabular-nums">
                  {t("{first} to {last} of {total}", {
                    first: formatCount(offset + 1),
                    last: formatCount(offset + items.length),
                    total: formatCount(total),
                  })}
                </span>
                <span className="flex gap-3">
                  <Button
                    disabled={offset === 0}
                    onClick={() => {
                      onOffset(Math.max(0, offset - PAGE_SIZE));
                    }}
                  >
                    {t("Previous")}
                  </Button>
                  <Button
                    disabled={offset + items.length >= total}
                    onClick={() => {
                      onOffset(offset + PAGE_SIZE);
                    }}
                  >
                    {t("Next")}
                  </Button>
                </span>
              </div>
              <div className="space-y-2 border-t border-line px-5 py-4">
                <div className="flex flex-wrap gap-3">
                  <a className={buttonClass()} href={api.optimizationExport("csv", filters)}>
                    {t("Export CSV")}
                  </a>
                  {filters.cluster_id && (
                    <a className={buttonClass()} href={api.optimizationExport("yaml", filters)}>
                      {t("Export YAML")}
                    </a>
                  )}
                </div>
                <p className="max-w-3xl text-sm text-muted">
                  {t(
                    "Both contain what the filters show; Excel opens the CSV. The YAML holds patches for one cluster and leaves out high risk. OPIP never applies them: use your own deployment process.",
                  )}
                </p>
              </div>
            </div>
          )
        }
      </QueryView>
    </Panel>
  );
}
