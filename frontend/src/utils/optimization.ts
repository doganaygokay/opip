import type {
  Advice,
  ContainerUsage,
  Decision,
  Flag,
  OptimizationFilters,
  OptimizationResource,
  Reason,
  Recommendation,
  Risk,
} from "../types/api";
import { t } from "../i18n";
import type { ChartLine } from "./charts";
import { formatGrowth, withUnit } from "./forecast";
import { formatBytes, formatCores } from "./format";
import { formatError } from "./performance";

export const GIB = 1024 ** 3;

/** Needs of a single container are small, so they get three digits instead of one decimal. */
export const RESOURCES: Record<
  OptimizationResource,
  {
    label: string;
    unit: "cores" | "bytes";
    format: (value: number) => string;
    total: (value: number) => string;
  }
> = {
  cpu: {
    label: t("CPU"),
    unit: "cores",
    format: (value) => formatError(value, "cores"),
    total: (value) => withUnit(formatCores(value), "cores"),
  },
  memory: { label: t("Memory"), unit: "bytes", format: formatBytes, total: formatBytes },
};
export const RESOURCE_NAMES = ["cpu", "memory"] as const;

export const DECISIONS: Record<Decision, string> = {
  reduce: t("Request less"),
  increase: t("Request more"),
  keep: t("Keep as it is"),
  none: t("No recommendation"),
};

export const RISKS: Record<Risk, string> = {
  low: t("Low risk"),
  medium: t("Medium risk"),
  high: t("High risk"),
};

const SHARED_REASONS = {
  below_request: t("Usage stays well below the request."),
  above_request: t("Usage is above the request."),
  fits: t("The request fits the usage."),
  small_margin: t("The request covers the usage, with less than the chosen safety margin."),
  no_request: t("No request is set, so the scheduler does not reserve anything."),
  short_history: t("Less than 7 days of measurements: not every weekday was seen."),
  low_coverage: t("Too many measurements are missing for this cluster's minimum coverage."),
  not_running: t("Nothing was measured on the last day; it probably no longer runs."),
  not_measured: t("Not measured."),
};
const REASONS: Record<OptimizationResource, Partial<Record<Reason, string>>> = {
  cpu: {
    throttled: t(
      "The CPU limit slows it down, so its usage does not show how much it needs. Raise the limit first.",
    ),
    unstable: t("Usage differs too much from day to day for a single number."),
  },
  memory: {
    oom_kills: t("It was killed for lack of memory, so it must not get less."),
    leak: t(
      "Memory climbs until a restart, which looks like a leak. More memory only delays the next restart.",
    ),
    growing: t("Memory use is growing steadily, so the request stays."),
  },
};
export const reasonText = (resource: OptimizationResource, reason: Reason): string =>
  REASONS[resource][reason] ??
  (SHARED_REASONS as Partial<Record<Reason, string>>)[reason] ??
  reason;

export const FLAGS: Record<Flag, string> = {
  throttled: t("Slowed down by its CPU limit"),
  autoscaled: t(
    "The number of replicas changes often. An autoscaler that aims at a share of the CPU request starts more replicas when the request gets smaller.",
  ),
  critical: t("In a critical namespace"),
  short_period: t("Less than 14 days measured"),
  large_cut: t("Less than half of the present request: lower it in steps"),
  peaks_above: t("At least 1% of the measurements are above the recommended request"),
  rising: t("Usage rose in the last week"),
  oom_kills: t("Killed for lack of memory"),
  leak: t("Looks like a memory leak"),
  growing: t("Memory use is growing"),
  restarts: t("Restarts often"),
  average_only: t("Only the average of the replicas was measured, not the busiest one"),
};

/** Both resources share some warnings; each is shown once. */
export const flagsOf = ({ cpu, memory }: Pick<Recommendation, "cpu" | "memory">): Flag[] => [
  ...new Set([...cpu.flags, ...memory.flags]),
];

/** The share of all replicas that the recommendation frees, or needs in addition. */
export function gainText(resource: OptimizationResource, gain: number): string {
  if (gain === 0) return "0";
  const { unit, total } = RESOURCES[resource];
  // formatGrowth has more digits for small amounts, and the sign.
  return Math.abs(gain) < 10
    ? formatGrowth(gain, unit)
    : (gain > 0 ? "+" : "−") + total(Math.abs(gain));
}

export const changes = ({ decision }: Advice) => decision === "reduce" || decision === "increase";

const FILTER_NAMES = [
  "environment",
  "namespace",
  "search",
  "resource",
  "decision",
  "risk",
  "min_gain",
  "min_coverage_pct",
  "issue",
  "sort",
] as const;
export type FilterName = (typeof FILTER_NAMES)[number];

export const ALL_OF = { real: "_real", synthetic: "_synthetic" } as const;

/** The address holds the filters. `min_gain` is in cores or GiB there, as it is typed. */
export function filtersFrom(search: URLSearchParams, scope: string): OptimizationFilters {
  const filters: OptimizationFilters =
    scope === ALL_OF.real
      ? { kind: "real" }
      : scope === ALL_OF.synthetic
        ? { kind: "synthetic" }
        : { cluster_id: scope };
  for (const name of FILTER_NAMES) {
    const value = search.get(name);
    if (value) filters[name] = value;
  }
  if (filters.min_gain && filters.resource === "memory") {
    filters.min_gain = String(Number(filters.min_gain) * GIB);
  }
  if (!filters.resource) delete filters.min_gain;
  return filters;
}

export const hasFilters = (search: URLSearchParams) =>
  FILTER_NAMES.some((name) => name !== "sort" && search.get(name));

/** Usage of one container with what it requests now and what is recommended. */
export function usageLines(
  usage: ContainerUsage,
  resource: OptimizationResource,
  { request, recommended, limit }: Advice,
): ChartLine[] {
  const line = (
    name: string,
    color: ChartLine["color"],
    values: ChartLine["values"],
    dashed = false,
  ): ChartLine => ({ name, color, dashed, values, statistics: null });
  const level = (name: string, color: ChartLine["color"], value: number | null) =>
    value === null
      ? []
      : [
          line(
            name,
            color,
            usage.timestamps.map(() => value),
            true,
          ),
        ];
  return [
    line(t("Busiest replica"), "--observed", usage[`${resource}_busiest`]),
    line(t("Average of the replicas"), "--series-2", usage[`${resource}_average`]),
    ...level(t("Request"), "--ink", request),
    ...(recommended === request ? [] : level(t("Recommended request"), "--forecast", recommended)),
    ...level(t("Limit"), "--muted", limit),
  ].filter(({ values }) => values.some((value) => value !== null));
}
