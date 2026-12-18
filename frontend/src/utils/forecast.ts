import type {
  Cluster,
  Crossing,
  ForecastChart,
  Evidence,
  ForecastModel,
  ForecastSeries,
  ModelChoice,
  NodeRequirement,
} from "../types/api";
import { type Band, type ChartLine, UNITS } from "./charts";
import { formatCount, formatDate } from "./format";
import { locale, plural, t } from "../i18n";

export const MODELS: Record<ForecastModel, { label: string; description: string }> = {
  huber: {
    label: t("Huber regression"),
    description: t("Constant growth. Short peaks have little influence. A good first choice."),
  },
  theil_sen: {
    label: t("Theil-Sen regression"),
    description: t("Constant growth, as the median of many slopes. Peaks have little influence."),
  },
  linear: {
    label: t("Linear regression"),
    description: t("Constant growth. Every day counts equally, so peaks can distort it."),
  },
  exponential_smoothing: {
    label: t("Exponential smoothing"),
    description: t("Continues the recent level with the weekly pattern. No growth."),
  },
  seasonal_naive: {
    label: t("Seasonal naive"),
    description: t("Repeats the last week. No growth; a baseline for the other models."),
  },
  naive: {
    label: t("Naive"),
    description: t("Repeats the last measured hour. No growth; the simplest baseline."),
  },
};
export const AUTOMATIC = {
  label: t("Automatic choice"),
  description: t("Tests all models on past data and takes the best one for each metric."),
};
export const choiceLabel = (model: ModelChoice) =>
  model === "auto" ? AUTOMATIC.label : MODELS[model].label;
export const hasTrend = (model: ForecastModel) =>
  model === "linear" || model === "huber" || model === "theil_sen";

export const EVIDENCE: Record<Evidence, string> = {
  sufficient: t("Tested"),
  limited: t("Few tests"),
  none: t("Not tested"),
};

type WarningField = "cpu_warning_pct" | "memory_warning_pct" | "pod_warning_pct";

const METRICS: Partial<Record<string, { label: string; warning: WarningField }>> = {
  cluster_cpu_request: { label: t("CPU request"), warning: "cpu_warning_pct" },
  cluster_cpu_usage: { label: t("CPU usage"), warning: "cpu_warning_pct" },
  cluster_memory_request: { label: t("Memory request"), warning: "memory_warning_pct" },
  cluster_memory_working_set: { label: t("Memory working set"), warning: "memory_warning_pct" },
  cluster_pods_running: { label: t("Running pods"), warning: "pod_warning_pct" },
};
export const FORECAST_METRICS = Object.keys(METRICS);
export const metricLabel = (name: string) => METRICS[name]?.label ?? name;

/** Only whole pods exist. */
export const formatterOf = (unit: ForecastSeries["unit"]) =>
  unit === "count" ? formatCount : UNITS[unit].format;

/** The threshold of the cluster, if the forecast has it: it may have changed since. */
export function defaultThreshold(series: ForecastSeries, cluster: Cluster | undefined): number {
  const field = METRICS[series.metric_name]?.warning;
  const wanted = (field && cluster?.[field]) ?? 80;
  return series.crossings.some(({ threshold_pct }) => threshold_pct === wanted) ? wanted : 80;
}

const DAY_MS = 86_400_000;
export const daysBetween = (from: string, to: string) =>
  Math.floor((new Date(to).getTime() - new Date(from).getTime()) / DAY_MS);

export const formatDays = (days: number) => plural(days, "{count} day", "{count} days");

/** The main result in one sentence, without a date unless there is one. */
export function headline(
  series: ForecastSeries,
  crossing: Crossing | undefined,
  horizonDays: number,
  model: ForecastModel,
): string {
  const name = metricLabel(series.metric_name);
  if (!crossing) return t("{name}: capacity was not measured, so there is no threshold.", { name });
  const share = t("{threshold_pct}% of capacity", {
    threshold_pct: String(crossing.threshold_pct),
  });
  if (crossing.peak === "exceeded")
    return t("{name}: {share} is already reached at peak hours.", { name, share });
  if (crossing.peak === "reached" && crossing.peak_at) {
    const peak = formatDate(crossing.peak_at);
    return crossing.average_at
      ? t("{name}: {share} expected at peak hours on {peak}, and on average on {average}.", {
          name,
          share,
          peak,
          average: formatDate(crossing.average_at),
        })
      : t("{name}: {share} expected at peak hours on {peak}.", { name, share, peak });
  }
  if (crossing.peak === "not_growing") {
    return hasTrend(model)
      ? t("{name}: no growth, so no date is expected for {share}.", { name, share })
      : t("{name}: this model assumes no growth, so it gives no date for {share}.", {
          name,
          share,
        });
  }
  return t("{name}: {share} is not expected within {horizon_days}.", {
    name,
    share,
    horizon_days: formatDays(horizonDays),
  });
}

const twoDecimals = new Intl.NumberFormat(locale, { maximumFractionDigits: 2 });

export const withUnit = (value: string, unit: ForecastSeries["unit"]) =>
  unit === "cores" ? t("{value} cores", { value }) : value;

/** Growth with its sign, precise enough for small daily amounts. */
export function formatGrowth(value: number, unit: ForecastSeries["unit"]): string {
  const sign = value > 0 ? "+" : value < 0 ? "−" : "";
  const size = Math.abs(value);
  if (unit === "bytes") return sign + UNITS.bytes.format(size);
  return sign + withUnit(twoDecimals.format(size), unit);
}

export function nodesSentence(
  { current, planned, required, required_upper, additional, resources }: NodeRequirement,
  headroomPct: number,
): string {
  const scarcest = resources
    .filter(({ nodes }) => nodes === required)
    .map(({ metric }) => metricLabel(metric))
    .join(", ");
  const sentences = [
    t("The highest expected demand needs {nodes} nodes with {headroom}% headroom.", {
      nodes: formatCount(required),
      headroom: headroomPct,
    }),
    t("There are {current} today.", { current: formatCount(current) }),
  ];
  const moved = formatCount(Math.abs(planned));
  if (planned > 0) sentences.push(t("Planned events add {count}.", { count: moved }));
  if (planned < 0) sentences.push(t("Planned events remove {count}.", { count: moved }));
  if (additional > 0) {
    sentences.push(t("Nodes missing: {count}.", { count: formatCount(additional) }));
  }
  sentences.push(t("Scarcest resource: {names}.", { names: scarcest }));
  if (required_upper !== null && required_upper > required) {
    sentences.push(
      t("The upper bound of the 80% interval needs {nodes}.", {
        nodes: formatCount(required_upper),
      }),
    );
  }
  return sentences.join(" ");
}

export type IntervalLevel = 80 | 95;

/** Turns a response into what the chart draws. */
export function forecastLines(
  chart: ForecastChart,
  thresholdPct: number,
  level: IntervalLevel,
): { lines: ChartLine[]; band: Band | undefined } {
  const line = (
    name: string,
    color: ChartLine["color"],
    values: ChartLine["values"],
    dashed = false,
  ): ChartLine => ({ name, color, dashed, values, statistics: null });
  const known = (values: ChartLine["values"]) => values.some((value) => value !== null);

  const threshold = chart.capacity.map((value) =>
    value === null ? null : (value * thresholdPct) / 100,
  );
  const lines = [
    line(t("Measured"), "--observed", chart.observed),
    line(t("Model over the past"), "--forecast", chart.fitted, true),
    line(t("Forecast"), "--forecast", chart.forecast),
    line(t("Forecast without events"), "--series-1", chart.without_events, true),
    line(t("Capacity"), "--ink", chart.capacity),
    line(
      t("{threshold_pct}% of capacity", { threshold_pct: String(thresholdPct) }),
      "--muted",
      threshold,
      true,
    ),
  ].filter(({ values }) => known(values));

  const lower = level === 80 ? chart.lower_80 : chart.lower_95;
  const upper = level === 80 ? chart.upper_80 : chart.upper_95;
  const band = known(upper)
    ? {
        name: t("{level}% prediction interval", { level: String(level) }),
        color: "--forecast" as const,
        lower,
        upper,
      }
    : undefined;
  return { lines, band };
}
