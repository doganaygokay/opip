import type { EChartsCoreOption } from "echarts/core";
import type { MetricHistory, Unit } from "../types/api";
import { formatBytes, formatCores, formatPercent, formatTime, formatWholePercent } from "./format";
import { t } from "../i18n";

export type Statistic = "average" | "maximum" | "minimum";

/** Names of CSS variables. The chart reads their current values, so it follows the theme. */
export const SERIES_COLORS = [
  "--series-1",
  "--series-2",
  "--series-3",
  "--series-4",
  "--series-5",
  "--series-6",
] as const;
const LINE_COLORS = [...SERIES_COLORS, "--observed", "--forecast", "--ink", "--muted"] as const;
export const COLOR_TOKENS = [...LINE_COLORS, "--line", "--surface"] as const;
export type ColorToken = (typeof LINE_COLORS)[number];
export type Colors = Record<(typeof COLOR_TOKENS)[number], string>;

const GIB = 1024 ** 3;

/** Axis steps are round numbers in the displayed unit, so values are converted before drawing. */
export const UNITS: Record<
  Unit,
  { divisor: number; axis: (value: number) => string; format: (value: number) => string }
> = {
  cores: {
    divisor: 1,
    axis: formatCores,
    format: (value) => t("{value} cores", { value: formatCores(value) }),
  },
  bytes: {
    divisor: GIB,
    axis: (value) => t("{value} GiB", { value: formatCores(value) }),
    format: formatBytes,
  },
  count: { divisor: 1, axis: formatCores, format: formatCores },
  ratio: {
    divisor: 0.01,
    axis: formatWholePercent,
    format: (value) => formatPercent(value * 100),
  },
};

/** What to draw: a series of the response, possibly multiplied, or a constant. */
export interface LineSpec {
  name: string;
  color: ColorToken;
  dashed?: boolean;
  metric?: string;
  clusterId?: string;
  factor?: number;
  constant?: number;
}

export interface ChartLine {
  name: string;
  color: ColorToken;
  dashed: boolean;
  /** In the unit of the metric, one per timestamp; null where nothing was measured. */
  values: (number | null)[];
  statistics: { average: number; minimum: number; maximum: number; latest: number } | null;
}

/** Looks the lines up in the response. Lines without any data are returned by name. */
export function selectLines(
  history: MetricHistory,
  specs: LineSpec[],
  statistic: Statistic,
): { lines: ChartLine[]; missing: string[] } {
  const lines: ChartLine[] = [];
  const missing: string[] = [];
  for (const { name, color, dashed = false, metric, clusterId, factor = 1, constant } of specs) {
    if (constant !== undefined) {
      const values = history.timestamps.map(() => constant);
      lines.push({ name, color, dashed, values, statistics: null });
      continue;
    }
    const series = history.series.find(
      (item) => item.metric === metric && (!clusterId || item.cluster_id === clusterId),
    );
    if (!series) {
      missing.push(name);
      continue;
    }
    const { average, minimum, maximum, latest } = series.statistics;
    lines.push({
      name,
      color,
      dashed,
      values: series[statistic].map((value) => (value === null ? null : value * factor)),
      statistics: {
        average: average * factor,
        minimum: minimum * factor,
        maximum: maximum * factor,
        latest: latest * factor,
      },
    });
  }
  return { lines, missing };
}

/** Each line as a part of their sum. Only where every line has a value: a gap is not zero. */
export function toShares(lines: ChartLine[]): ChartLine[] {
  const measured = lines.filter(({ statistics }) => statistics);
  const totals = (measured[0]?.values ?? []).map((_, index) => {
    const values = measured.map((line) => line.values[index] ?? null);
    return values.every((value) => value !== null)
      ? values.reduce((sum, value) => sum + value, 0)
      : null;
  });
  return measured.map((line) => {
    const values = line.values.map((value, index) => {
      const total = totals[index];
      return value !== null && total ? value / total : null;
    });
    const known = values.filter((value) => value !== null);
    return {
      ...line,
      values,
      statistics:
        known.length === 0
          ? null
          : {
              average: known.reduce((sum, value) => sum + value, 0) / known.length,
              minimum: Math.min(...known),
              maximum: Math.max(...known),
              latest: known.at(-1) ?? 0,
            },
    };
  });
}

/** A filled area between two bounds, null where there is none. */
export interface Band {
  name: string;
  color: ColorToken;
  lower: (number | null)[];
  upper: (number | null)[];
}

/** Drawn as a numbered line at its start. The number refers to a list next to the chart. */
export interface EventMarker {
  name: string;
  starts_at: string;
  ends_at: string | null;
}

interface Extras {
  band?: Band;
  events?: EventMarker[];
  /** A vertical line with a label. */
  marker?: { at: string; label: string };
}

/** Built from text nodes: names come from imported files and must not become markup. */
function tooltip(
  timestamps: string[],
  lines: ChartLine[],
  unit: Unit,
  colors: Colors,
  index: number,
  { band, marker, events = [] }: Extras,
): HTMLElement {
  const endsAtMarker = marker !== undefined;
  const root = document.createElement("div");
  const title = document.createElement("div");
  title.textContent = formatTime(timestamps[index] ?? "");
  root.append(title);
  for (const line of lines) {
    const value = line.values[index] ?? null;
    // Past and future lines of a forecast end at its start; that is not missing data.
    if (value === null && endsAtMarker) continue;
    const row = document.createElement("div");
    const key = document.createElement("span");
    key.style.cssText = `display:inline-block;width:14px;margin-right:8px;vertical-align:middle;border-top:2px ${line.dashed ? "dashed" : "solid"} ${colors[line.color]}`;
    const number = document.createElement("strong");
    number.textContent = value === null ? t("No data") : UNITS[unit].format(value);
    row.append(key, number, ` ${line.name}`);
    root.append(row);
  }
  const low = band?.lower[index] ?? null;
  const high = band?.upper[index] ?? null;
  if (band && low !== null && high !== null) {
    const { format } = UNITS[unit];
    const row = document.createElement("div");
    row.textContent = t("{name}: {low} to {high}", {
      name: band.name,
      low: format(low),
      high: format(high),
    });
    root.append(row);
  }
  const now = new Date(timestamps[index] ?? "").getTime();
  const next = new Date(timestamps[index + 1] ?? "").getTime() || now + 1;
  for (const { name, starts_at, ends_at } of events) {
    // Lasting events are named where they start, others for as long as they go on.
    const start = new Date(starts_at).getTime();
    const end = ends_at ? new Date(ends_at).getTime() : start + 1;
    if (start >= next || end <= now) continue;
    const row = document.createElement("div");
    row.textContent = t("Event: {name}", { name });
    root.append(row);
  }
  return root;
}

/** Two stacked lines: an invisible lower bound, and the width of the band filled above it. */
function bandSeries(times: number[], band: Band | undefined, divisor: number, colors: Colors) {
  if (!band) return [];
  const width = band.upper.map((high, index) => {
    const low = band.lower[index] ?? null;
    return high === null || low === null ? null : high - low;
  });
  return [band.lower, width].map((values, position) => ({
    type: "line",
    name: band.name,
    stack: "band",
    stackStrategy: "all",
    symbol: "none",
    silent: true,
    color: colors[band.color],
    lineStyle: { opacity: 0 },
    emphasis: { disabled: true },
    ...(position === 1 && { areaStyle: { opacity: 0.25 } }),
    data: times.map((time, index) => {
      const value = values[index] ?? null;
      return [time, value === null ? null : value / divisor];
    }),
  }));
}

function markLine(marker: Extras["marker"], events: EventMarker[], colors: Colors) {
  return {
    silent: true,
    symbol: "none",
    lineStyle: { color: colors["--muted"], type: "solid", width: 1 },
    data: [
      ...(marker
        ? [
            {
              xAxis: new Date(marker.at).getTime(),
              label: {
                formatter: marker.label,
                color: colors["--muted"],
                position: "start",
                distance: -18,
                align: "left",
                padding: [0, 0, 0, 6],
              },
            },
          ]
        : []),
      ...events.map(({ starts_at }, index) => ({
        xAxis: new Date(starts_at).getTime(),
        lineStyle: { type: "dotted" },
        label: { formatter: String(index + 1), color: colors["--ink"], position: "end" },
      })),
    ],
  };
}

export function buildOption(
  timestamps: string[],
  lines: ChartLine[],
  unit: Unit,
  colors: Colors,
  { band, marker, events = [] }: Extras = {},
): EChartsCoreOption {
  const { divisor, axis } = UNITS[unit];
  const times = timestamps.map((stamp) => new Date(stamp).getTime());
  return {
    animation: false,
    // A canvas cannot inherit the font of the page.
    textStyle: { fontFamily: getComputedStyle(document.body).fontFamily },
    grid: { left: 8, right: 16, top: events.length > 0 ? 24 : 12, bottom: 4, containLabel: true },
    xAxis: {
      type: "time",
      axisLine: { lineStyle: { color: colors["--line"] } },
      axisTick: { show: false },
      axisLabel: { color: colors["--muted"], fontSize: 12, hideOverlap: true },
      splitLine: { show: false },
    },
    yAxis: {
      type: "value",
      min: 0,
      axisLabel: { color: colors["--muted"], fontSize: 12, formatter: axis },
      splitLine: { lineStyle: { color: colors["--line"] } },
    },
    tooltip: {
      trigger: "axis",
      axisPointer: { type: "line", lineStyle: { color: colors["--muted"], type: "solid" } },
      backgroundColor: colors["--surface"],
      borderColor: colors["--line"],
      textStyle: { color: colors["--ink"], fontSize: 13 },
      formatter: (params: { dataIndex: number }[]) =>
        tooltip(timestamps, lines, unit, colors, params[0]?.dataIndex ?? 0, {
          band,
          marker,
          events,
        }),
    },
    series: [
      ...bandSeries(times, band, divisor, colors),
      ...lines.map((line, position) => ({
        type: "line",
        name: line.name,
        connectNulls: false,
        symbol: "none",
        color: colors[line.color],
        lineStyle: { width: line.dashed ? 1.5 : 2, type: line.dashed ? "dashed" : "solid" },
        emphasis: { disabled: true },
        ...((marker ?? events.length > 0) &&
          position === 0 && { markLine: markLine(marker, events, colors) }),
        data: times.map((time, index) => {
          const value = line.values[index] ?? null;
          const point = [time, value === null ? null : value / divisor];
          // A measurement between two gaps has no line to either side; draw it as a dot.
          const alone =
            value !== null &&
            (line.values[index - 1] ?? null) === null &&
            (line.values[index + 1] ?? null) === null;
          return alone ? { value: point, symbol: "circle", symbolSize: 4 } : point;
        }),
      })),
    ],
  };
}
