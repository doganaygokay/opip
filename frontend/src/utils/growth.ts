import type {
  LimitCrossing,
  ForecastChart,
  GroupView,
  GrowthResource,
  MetricHistory,
  NamespaceRate,
  Planning,
  ScenarioResult,
  Unit,
} from "../types/api";
import { type ChartLine, type ColorToken, UNITS } from "./charts";
import { formatCores, formatCount, formatDate } from "./format";
import { plural, t } from "../i18n";

export const RESOURCE_LABELS: Record<GrowthResource, string> = {
  cpu_request: t("CPU request"),
  memory_request: t("Memory request"),
  pods: t("Running pods"),
  cpu_usage: t("CPU in use"),
  memory_working_set: t("Memory working set"),
};

/** Demand metric of each resource, as the stored forecasts name it. */
export const DEMAND_METRIC: Record<GrowthResource, string> = {
  cpu_request: "cluster_cpu_request",
  memory_request: "cluster_memory_request",
  pods: "cluster_pods_running",
  cpu_usage: "cluster_cpu_usage",
  memory_working_set: "cluster_memory_working_set",
};

export const CASE_LABELS = {
  low: t("Low"),
  base: t("Base"),
  high: t("High"),
} as const;

/** Days ahead in which the namespace projection looks for the planning limit (backend: ten years). */
export const HORIZON_DAYS = 3650;

/** Events a month, with the covered days when the source starts inside the window. */
export function rateText(rate: NamespaceRate): string {
  if (rate.per_month === null) return t("Unknown");
  const amount = rate.per_month < 10 ? formatCores(rate.per_month) : formatCount(rate.per_month);
  if (rate.complete) return amount;
  const days = Math.round(rate.covered_days);
  return t("{amount} (over {days})", {
    amount,
    days: plural(days, "{count} day", "{count} days", { count: formatCount(days) }),
  });
}

export function rateFor(rates: NamespaceRate[], window: number): NamespaceRate | undefined {
  return rates.find((item) => item.window_days === window);
}

export function formatAmount(unit: Unit, value: number | null): string {
  return value === null ? t("Unknown") : UNITS[unit].format(value);
}

/** One sentence for a threshold: when, or why there is no date. */
export function crossingText(
  crossing: Pick<LimitCrossing, "status" | "day" | "at">,
  horizon: number,
): string {
  switch (crossing.status) {
    case "exceeded":
      return t("Already reached");
    case "reached":
      return crossing.at === null || crossing.day === null
        ? t("Reached")
        : t("{date}, in {days}", {
            date: formatDate(crossing.at),
            days: plural(crossing.day, "{count} day", "{count} days", {
              count: formatCount(crossing.day),
            }),
          });
    case "beyond_horizon":
      return t("Not within {days}", {
        days: plural(horizon, "{count} day", "{count} days", {
          count: formatCount(horizon),
        }),
      });
    case "not_growing":
      return t("Not growing: no date");
    case "no_capacity":
      return t("No capacity to fill");
    case "no_data":
      return t("No rate known yet");
  }
}

/** The latest day to ask for capacity, or that the request is late already. */
export function requestText(planning: Planning): string {
  if (planning.request_by === null) return t("No request needed within the horizon");
  if (planning.overdue) {
    return t("Request overdue since {date}", {
      date: formatDate(planning.request_by),
    });
  }
  return t("Request by {date}", { date: formatDate(planning.request_by) });
}

/** Means of the groups, each group weighing the same, as a starting point for a scenario. */
export function typicalGroup(view: GroupView): Partial<Record<GrowthResource, number | null>> {
  const mean = (
    metric: "cpu_request" | "memory_request" | "pods" | "cpu_usage" | "memory_working_set",
  ) => view.typical[metric]?.mean ?? null;
  return {
    cpu_request: mean("cpu_request"),
    memory_request: mean("memory_request"),
    pods: mean("pods"),
    cpu_usage: mean("cpu_usage"),
    memory_working_set: mean("memory_working_set"),
  };
}

const DAY_MS = 86_400_000;
const day = (iso: string) => iso.slice(0, 10);

function daily(timestamps: string[], values: (number | null)[]): Map<string, number> {
  const sums = new Map<string, [number, number]>();
  timestamps.forEach((stamp, index) => {
    const value = values[index];
    if (value === null || value === undefined) return;
    const key = day(stamp);
    const [sum, count] = sums.get(key) ?? [0, 0];
    sums.set(key, [sum + value, count + 1]);
  });
  return new Map([...sums].map(([key, [sum, count]]) => [key, sum / count]));
}

export interface ScenarioChart {
  timestamps: string[];
  lines: ChartLine[];
  unit: Unit;
}

function line(
  name: string,
  color: ColorToken,
  dashed: boolean,
  values: (number | null)[],
): ChartLine {
  const known = values.filter((value): value is number => value !== null);
  const statistics = known.length
    ? {
        average: known.reduce((sum, value) => sum + value, 0) / known.length,
        minimum: Math.min(...known),
        maximum: Math.max(...known),
        latest: known[known.length - 1] ?? 0,
      }
    : null;
  return { name, color, dashed, values, statistics };
}

/**
 * Daily lines of one resource: what was measured, the stored forecast and the scenario cases, each
 * apart. The scenario band is not a prediction interval and is never drawn as one.
 */
export function scenarioChart(
  result: ScenarioResult,
  resource: GrowthResource,
  measured?: MetricHistory,
  stored?: ForecastChart,
): ScenarioChart | null {
  const found = result.resources.find((item) => item.resource === resource);
  if (!found || !result.origin || found.cases.length === 0) return null;
  const origin = new Date(result.origin).getTime();
  const future = new Map<string, number>();
  const cases = found.cases.map((item) => {
    const values = new Map<string, number>();
    item.path.forEach((value, index) => {
      const key = day(new Date(origin + index * DAY_MS).toISOString());
      values.set(key, value);
      future.set(key, 0);
    });
    return { item, values };
  });
  const series = measured?.series.find((item) => item.metric === DEMAND_METRIC[resource]);
  const observed = series
    ? daily(measured?.timestamps ?? [], series.average)
    : new Map<string, number>();
  const forecast = stored ? daily(stored.timestamps, stored.forecast) : new Map<string, number>();
  const keys = [...new Set([...observed.keys(), ...future.keys(), ...forecast.keys()])].sort();
  const pick = (values: Map<string, number>) => keys.map((key) => values.get(key) ?? null);
  const colors: ColorToken[] = ["--series-1", "--series-2", "--series-3"];
  const lines = [
    line(t("Measured"), "--observed", false, pick(observed)),
    ...(stored ? [line(t("Stored forecast"), "--forecast", false, pick(forecast))] : []),
    ...cases.map(({ item, values }, index) =>
      line(
        t("Scenario: {name}", { name: CASE_LABELS[item.name] }),
        colors[index] ?? "--series-4",
        true,
        pick(values),
      ),
    ),
  ];
  if (found.capacity !== null) {
    const limit =
      found.capacity * Math.min(result.threshold_pct / 100, 1 - result.reserve_pct / 100);
    lines.push(
      line(
        t("Capacity"),
        "--ink",
        false,
        keys.map(() => found.capacity),
      ),
    );
    lines.push(
      line(
        t("Planning limit"),
        "--muted",
        true,
        keys.map(() => limit),
      ),
    );
  }
  return {
    timestamps: keys.map((key) => `${key}T00:00:00Z`),
    lines,
    unit: found.unit,
  };
}

/** One address a line, or "address node" for an assigned one. Blank lines are left out. */
export function parseAssigned(text: string): Record<string, string> {
  const result: Record<string, string> = {};
  for (const row of text.split("\n")) {
    const [address, node = ""] = row.trim().split(/[\s,;]+/);
    if (address) result[address] = node;
  }
  return result;
}
