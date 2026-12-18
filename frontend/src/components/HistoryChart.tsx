import { lazy, Suspense, useMemo } from "react";
import { useColors } from "../hooks/useColors";
import type { MetricHistory, Unit } from "../types/api";
import {
  buildOption,
  type ChartLine,
  type EventMarker,
  type LineSpec,
  selectLines,
  type Statistic,
  toShares,
  UNITS,
} from "../utils/charts";
import { formatCores, formatInterval } from "../utils/format";
import { Panel } from "./Page";
import { EmptyState } from "./QueryState";
import { SyntheticBadge } from "./ui";
import { t } from "../i18n";

const Chart = lazy(() => import("./Chart"));

/** Legend and table in one: every figure can be read without hovering over the chart. */
function Figures({ title, lines, unit }: { title: string; lines: ChartLine[]; unit: Unit }) {
  // The title names the unit, which leaves room for four columns next to another chart.
  const format = unit === "cores" ? formatCores : UNITS[unit].format;
  return (
    <div className="overflow-x-auto border-t border-line pb-2">
      <table
        aria-label={t("Figures of {title}", { title })}
        className="w-full text-left text-sm tabular-nums"
      >
        <thead className="text-muted">
          <tr>
            {["", t("Average"), t("Lowest"), t("Highest"), t("Latest")].map((column) => (
              <th key={column} scope="col" className="px-3 py-2 font-medium first:pl-5 last:pr-5">
                {column || <span className="sr-only">{t("Line")}</span>}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {lines.map(({ name, color, dashed, statistics }, index) => (
            <tr key={index}>
              <th scope="row" className="py-1 pr-3 pl-5 font-normal whitespace-nowrap">
                <span
                  aria-hidden="true"
                  className="mr-2 inline-block w-4 border-t-2 align-middle"
                  style={{ borderColor: `var(${color})`, borderStyle: dashed ? "dashed" : "solid" }}
                />
                {name}
              </th>
              {(["average", "minimum", "maximum", "latest"] as const).map((key) => (
                <td key={key} className="px-3 py-1 whitespace-nowrap last:pr-5">
                  {statistics ? format(statistics[key]) : ""}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function resolutionText({ bucket_seconds, interval_seconds }: MetricHistory, statistic: Statistic) {
  if (bucket_seconds === null || bucket_seconds === interval_seconds) {
    return t("Each point is one measurement.");
  }
  const interval = formatInterval(bucket_seconds);
  if (statistic === "maximum") return t("Each point is the maximum of {interval}.", { interval });
  if (statistic === "minimum") return t("Each point is the minimum of {interval}.", { interval });
  return t("Each point is the average of {interval}.", { interval });
}

interface HistoryChartProps {
  title: string;
  history: MetricHistory;
  lines: LineSpec[];
  unit: Unit;
  statistic: Statistic;
  /** Draw each line as its part of the total instead of its value. */
  shares?: boolean;
  events?: EventMarker[];
}

const NO_EVENTS: EventMarker[] = [];

export function HistoryChart(props: HistoryChartProps) {
  const { title, history, lines: specs, unit, statistic, shares = false } = props;
  const { events = NO_EVENTS } = props;
  const colors = useColors();
  const { lines, missing } = useMemo(() => {
    const selected = selectLines(history, specs, statistic);
    if (!shares) return selected;
    // Without one of the parts there is no total to compare with.
    return { ...selected, lines: selected.missing.length > 0 ? [] : toShares(selected.lines) };
  }, [history, specs, statistic, shares]);
  const shownUnit = shares ? "ratio" : unit;
  const option = useMemo(
    () => buildOption(history.timestamps, lines, shownUnit, colors, { events }),
    [history, lines, shownUnit, colors, events],
  );
  return (
    <Panel title={shownUnit === "cores" ? t("{title}, cores", { title }) : title}>
      {lines.some(({ statistics }) => statistics) ? (
        <>
          <div className="px-3 pt-3">
            <Suspense fallback={<div className="h-64" />}>
              <Chart
                option={option}
                label={t("{title} over time. Figures follow in a table.", { title })}
              />
            </Suspense>
          </div>
          <p className="px-5 pt-1 pb-2 text-sm text-muted">
            {history.series.some(({ kind }) => kind === "synthetic") && (
              <span className="mr-2">
                <SyntheticBadge />
              </span>
            )}
            {resolutionText(history, statistic)}
            {missing.length > 0 && ` ${t("Not measured: {names}.", { names: missing.join(", ") })}`}
          </p>
          <Figures title={title} lines={lines} unit={shownUnit} />
        </>
      ) : (
        <EmptyState title={t("No data in this period")}>
          {missing.length > 0 && `${t("Not measured: {names}.", { names: missing.join(", ") })} `}
          {t("Choose a longer period, or check under data quality which metrics were imported.")}
        </EmptyState>
      )}
    </Panel>
  );
}
