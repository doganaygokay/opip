import { lazy, Suspense, useMemo } from "react";
import { useColors } from "../hooks/useColors";
import { useForecastChart } from "../hooks/useForecasts";
import type { Forecast, ForecastSeries } from "../types/api";
import { buildOption } from "../utils/charts";
import { forecastLines, type IntervalLevel, metricLabel } from "../utils/forecast";
import { markersWithin } from "../utils/events";
import { formatInterval } from "../utils/format";
import { EventLegend } from "./EventLegend";
import { QueryView } from "./QueryState";
import { LegendItem } from "./LinePanel";
import { SyntheticBadge } from "./ui";
import { t } from "../i18n";

const Chart = lazy(() => import("./Chart"));
// Enough of the past to judge the forecast, without squeezing it.
const MIN_HISTORY_DAYS = 28;

interface ForecastChartPanelProps {
  forecast: Forecast;
  series: ForecastSeries;
  thresholdPct: number;
  level: IntervalLevel;
  allHistory: boolean;
}

export function ForecastChartPanel(props: ForecastChartPanelProps) {
  const { forecast, series, thresholdPct, level, allHistory } = props;
  const colors = useColors();
  const query = useForecastChart(
    forecast.id,
    series.metric_name,
    allHistory ? undefined : Math.max(MIN_HISTORY_DAYS, forecast.horizon_days),
  );
  const { data } = query;
  const drawn = useMemo(() => {
    if (!data) return null;
    const { lines, band } = forecastLines(data, thresholdPct, level);
    const marker = { at: data.origin, label: t("Forecast starts") };
    const [first = data.origin] = data.timestamps;
    const end = new Date(data.timestamps.at(-1) ?? data.origin);
    const events = markersWithin(forecast.events, first, end.toISOString());
    const option = buildOption(data.timestamps, lines, data.unit, colors, {
      band,
      marker,
      events,
    });
    return { lines, band, events, option };
  }, [data, forecast.events, thresholdPct, level, colors]);
  const name = metricLabel(series.metric_name);

  return (
    <QueryView query={query} label={t("Loading chart")}>
      {({ bucket_seconds }) =>
        drawn && (
          <div className={`transition-opacity ${query.isPlaceholderData ? "opacity-50" : ""}`}>
            <div className="px-3 pt-3">
              <Suspense fallback={<div className="h-80" />}>
                <Chart
                  tall
                  option={drawn.option}
                  label={t(
                    "{name}: measured values and forecast over time. The results follow as text.",
                    { name },
                  )}
                />
              </Suspense>
            </div>
            <ul
              aria-label={t("Legend")}
              className="flex flex-wrap gap-x-5 gap-y-1 px-5 pt-2 text-sm"
            >
              {drawn.lines.map((line) => (
                <LegendItem key={line.name} line={line} />
              ))}
              {drawn.band && (
                <li>
                  <span
                    aria-hidden="true"
                    className="mr-2 inline-block h-3 w-4 bg-forecast/25 align-middle"
                  />
                  {drawn.band.name}
                </li>
              )}
            </ul>
            <EventLegend events={drawn.events} />
            <p className="px-5 pt-1 pb-4 text-sm text-muted">
              {forecast.dataset.kind === "synthetic" && (
                <span className="mr-2">
                  <SyntheticBadge />
                </span>
              )}
              {t("Each point is the average of {interval}.", {
                interval: formatInterval(bucket_seconds),
              })}{" "}
              {bucket_seconds > 3600 && `${t("Peak hours look lower here than in the results.")} `}
              {t(
                "After the newest measurement, capacity is assumed to stay, apart from planned events.",
              )}
            </p>
          </div>
        )
      }
    </QueryView>
  );
}
