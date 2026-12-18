import { TriangleAlert } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { useForecast } from "../hooks/useForecasts";
import type {
  Accuracy,
  Cluster,
  CrossingStatus,
  Forecast,
  ForecastModel,
  ForecastSeries,
} from "../types/api";
import {
  choiceLabel,
  daysBetween,
  defaultThreshold,
  EVIDENCE,
  formatDays,
  formatterOf,
  formatGrowth,
  hasTrend,
  headline,
  type IntervalLevel,
  metricLabel,
  MODELS,
  nodesSentence,
} from "../utils/forecast";
import { formatCount, formatDate, formatPercent, formatTime } from "../utils/format";
import { horizonText } from "../utils/performance";
import { StatTile } from "./Capacity";
import { ForecastChartPanel } from "./ForecastChartPanel";
import { Panel } from "./Page";
import { EmptyState, QueryView } from "./QueryState";
import { Facts, Field, RowHeader, SourceLabel, Table } from "./ui";
import { Rich } from "./Rich";
import { plural, t, tm } from "../i18n";

function Warnings({ items }: { items: string[] }) {
  if (items.length === 0) return null;
  return (
    <ul aria-label={t("Warnings")} className="space-y-1 rounded-md border border-bad/40 px-5 py-3">
      {items.map((item) => (
        <li key={item} className="flex gap-2">
          <TriangleAlert className="mt-1 size-4 shrink-0 text-bad" aria-hidden="true" />
          {tm(item)}
        </li>
      ))}
    </ul>
  );
}

interface MomentProps {
  status: CrossingStatus;
  at: string | null;
  forecast: Forecast;
  model: ForecastModel;
}

function Moment({ status, at, forecast, model }: MomentProps) {
  if (status === "reached" && at) {
    const days = daysBetween(forecast.origin, at);
    return (
      <>
        <span className="font-medium">{formatDate(at)}</span>
        <p className="text-muted">
          {days === 0 ? t("within a day") : plural(days, "after {count} day", "after {count} days")}
        </p>
      </>
    );
  }
  if (status === "exceeded")
    return <span className="font-medium text-bad">{t("Already reached")}</span>;
  if (status === "beyond_horizon") {
    return (
      <span className="text-muted">
        {t("Not within {horizon_days}", { horizon_days: formatDays(forecast.horizon_days) })}
      </span>
    );
  }
  return (
    <span className="text-muted">{hasTrend(model) ? t("No growth") : t("No growth assumed")}</span>
  );
}

function Thresholds({ forecast, series }: { forecast: Forecast; series: ForecastSeries }) {
  const { crossings, model } = series;
  return (
    <Panel title={t("When thresholds are reached")}>
      <Table
        label={t("Thresholds")}
        columns={[
          t("Share of capacity"),
          t("At peak hours"),
          t("On average"),
          t("Upper bound of 80% interval"),
        ]}
      >
        {crossings.map((item) => (
          <tr key={item.threshold_pct} className="align-top tabular-nums">
            <RowHeader>{formatPercent(item.threshold_pct)}</RowHeader>
            <td>
              <Moment status={item.peak} at={item.peak_at} forecast={forecast} model={model} />
            </td>
            <td>
              <Moment
                status={item.average}
                at={item.average_at}
                forecast={forecast}
                model={model}
              />
            </td>
            <td>
              {item.earliest_at ? (
                formatDate(item.earliest_at)
              ) : item.peak === "exceeded" ? (
                <span className="font-medium text-bad">{t("Already reached")}</span>
              ) : (
                <span className="text-muted">{t("No date")}</span>
              )}
            </td>
          </tr>
        ))}
      </Table>
    </Panel>
  );
}

const NODE_COLUMNS = [
  t("Resource"),
  t("Highest expected demand"),
  t("One node has"),
  t("Nodes needed"),
  t("Missing capacity"),
];

function Nodes({ forecast }: { forecast: Forecast }) {
  const { nodes, headroom_pct, series } = forecast;
  if (!nodes) {
    return (
      <Panel title={t("Worker nodes")}>
        <EmptyState title={t("Not calculated")}>
          {t(
            "CPU request, memory request, pods, their capacity and the number of workers are all needed. Leaving one out could hide the scarcest resource.",
          )}
        </EmptyState>
      </Panel>
    );
  }
  return (
    <Panel title={t("Worker nodes")}>
      <p className="px-5 pt-4">{nodesSentence(nodes, headroom_pct)}</p>
      <p className="px-5 pt-1 pb-3 text-sm text-muted">
        {t(
          "Theoretical: it assumes equal nodes and ignores fragmentation, affinity rules and the failure of a node.",
        )}
      </p>
      <Table label={t("Worker nodes by resource")} columns={NODE_COLUMNS}>
        {nodes.resources.map((item) => {
          const unit =
            series.find(({ metric_name }) => metric_name === item.metric)?.unit ?? "count";
          const format = formatterOf(unit);
          return (
            <tr key={item.metric} className="tabular-nums">
              <RowHeader>{metricLabel(item.metric)}</RowHeader>
              <td>{format(item.demand)}</td>
              <td>{format(item.per_node)}</td>
              <td>{formatCount(item.nodes)}</td>
              <td>{item.additional_capacity > 0 ? format(item.additional_capacity) : t("None")}</td>
            </tr>
          );
        })}
      </Table>
    </Panel>
  );
}

function growthNote(series: ForecastSeries): string {
  const { growth_per_day: growth, growth_low: low, growth_high: high, unit } = series;
  if (!hasTrend(series.model)) return t("Assumed by this model");
  const longer = t("{growth} a week, {growth2} in 30 days", {
    growth: formatGrowth(growth * 7, unit),
    growth2: formatGrowth(growth * 30, unit),
  });
  if (low === null || high === null) return longer;
  return t("{longer}. 95% interval per day: {low} to {high}", {
    longer,
    low: formatGrowth(low, unit),
    high: formatGrowth(high, unit),
  });
}

function AccuracyPanel({ series, accuracy }: { series: ForecastSeries; accuracy: Accuracy }) {
  const format = formatterOf(series.unit);
  const { bias, coverage_80: in80, coverage_95: in95 } = accuracy;
  return (
    <Panel title={t("Compared with what was measured since")}>
      <Facts
        items={[
          [t("Average error"), format(accuracy.mae)],
          [
            t("As share of demand (WAPE)"),
            accuracy.wape === null ? t("None") : formatPercent(accuracy.wape),
          ],
          [
            t("On average"),
            bias > 0
              ? t("{amount} too high", { amount: format(bias) })
              : t("{amount} too low", { amount: format(-bias) }),
          ],
          [t("Inside 80% interval"), in80 === null ? t("No interval") : formatPercent(in80)],
          [t("Inside 95% interval"), in95 === null ? t("No interval") : formatPercent(in95)],
          [t("Hours compared"), formatCount(accuracy.hours)],
          [t("Compared until"), formatTime(accuracy.until)],
        ]}
      />
      <p className="border-t border-line px-5 py-4 text-sm text-muted">
        {t("One comparison, not a rule for other periods.")}
      </p>
    </Panel>
  );
}

interface EventsPanelProps {
  series: ForecastSeries;
  plain: NonNullable<ForecastSeries["without_events"]>;
  threshold: number;
  forecast: Forecast;
}

function EventsPanel({ series, plain, threshold, forecast }: EventsPanelProps) {
  const { unit, effects } = series;
  const format = formatterOf(unit);
  const rows = [
    { name: t("With events"), values: series },
    { name: t("Without events"), values: plain },
  ];
  return (
    <Panel title={t("What the events change")}>
      <Table
        label={t("Forecast with and without events")}
        columns={[
          t("Forecast"),
          t("Growth per day"),
          t("Highest hour"),
          t("{threshold}% at peak hours", { threshold: String(threshold) }),
          t("{threshold}% on average", { threshold: String(threshold) }),
        ]}
      >
        {rows.map(({ name, values }) => {
          const crossing = values.crossings.find(
            ({ threshold_pct }) => threshold_pct === threshold,
          );
          const moment = (status: CrossingStatus | undefined, at: string | null | undefined) =>
            status ? (
              <Moment status={status} at={at ?? null} forecast={forecast} model={series.model} />
            ) : (
              t("No threshold")
            );
          return (
            <tr key={name} className="align-top tabular-nums">
              <RowHeader>{name}</RowHeader>
              <td>{formatGrowth(values.growth_per_day, unit)}</td>
              <td>{format(values.peak)}</td>
              <td>{moment(crossing?.peak, crossing?.peak_at)}</td>
              <td>{moment(crossing?.average, crossing?.average_at)}</td>
            </tr>
          );
        })}
      </Table>
      {effects.length > 0 && (
        <div className="border-t border-line">
          <Table
            label={t("Effects of events")}
            columns={[t("Event"), t("Effect"), "95% interval", t("Origin")]}
          >
            {effects.map((effect) => {
              const ramp =
                forecast.events.find(({ id }) => id === effect.event_id)?.kind === "ramp";
              return (
                <tr key={effect.event_id} className="tabular-nums">
                  <RowHeader>{effect.name}</RowHeader>
                  <td>
                    {ramp
                      ? t("{growth} a day", { growth: formatGrowth(effect.amount, unit) })
                      : formatGrowth(effect.amount, unit)}
                  </td>
                  <td>
                    {effect.low === null || effect.high === null
                      ? t("None")
                      : t("{low} to {high}", {
                          low: formatGrowth(effect.low, unit),
                          high: formatGrowth(effect.high, unit),
                        })}
                  </td>
                  <td>
                    {effect.estimated ? t("Estimated from measurements") : t("As registered")}
                  </td>
                </tr>
              );
            })}
          </Table>
        </div>
      )}
      <p className="border-t border-line px-5 py-4 text-sm text-muted">
        {t(
          "Measurements are never changed. An event that already happened is separated from growth and is not added a second time.",
        )}
      </p>
    </Panel>
  );
}

interface ResultProps {
  forecast: Forecast;
  cluster: Cluster;
  metric: string;
  onMetricChange: (metric: string) => void;
}

function Result({ forecast, cluster, metric, onMetricChange }: ResultProps) {
  const [chosen, setChosen] = useState<number>();
  const [level, setLevel] = useState<IntervalLevel>(80);
  const [allHistory, setAllHistory] = useState(false);
  const series =
    forecast.series.find(({ metric_name }) => metric_name === metric) ?? forecast.series[0];
  if (!series) return null;

  const format = formatterOf(series.unit);
  const selected = series.crossings.find(({ threshold_pct }) => threshold_pct === chosen);
  const threshold = selected?.threshold_pct ?? defaultThreshold(series, cluster);
  const crossing = series.crossings.find(({ threshold_pct }) => threshold_pct === threshold);
  const { capacity } = series;
  const share = (value: number) =>
    capacity
      ? t("{value} of capacity", { value: formatPercent((value / capacity) * 100) })
      : undefined;
  const horizon = horizonText(forecast.horizon_days);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end gap-4">
        <div className="w-56">
          <Field label={t("Metric")}>
            {(props) => (
              <select
                {...props}
                value={series.metric_name}
                onChange={(event) => {
                  onMetricChange(event.target.value);
                }}
              >
                {forecast.series.map(({ metric_name }) => (
                  <option key={metric_name} value={metric_name}>
                    {metricLabel(metric_name)}
                  </option>
                ))}
              </select>
            )}
          </Field>
        </div>
        {crossing && (
          <div className="w-40">
            <Field label={t("Threshold")}>
              {(props) => (
                <select
                  {...props}
                  value={threshold}
                  onChange={(event) => {
                    setChosen(Number(event.target.value));
                  }}
                >
                  {series.crossings.map(({ threshold_pct }) => (
                    <option key={threshold_pct} value={threshold_pct}>
                      {formatPercent(threshold_pct)}
                    </option>
                  ))}
                </select>
              )}
            </Field>
          </div>
        )}
        <div className="w-40">
          <Field label={t("Prediction interval")}>
            {(props) => (
              <select
                {...props}
                value={level}
                onChange={(event) => {
                  setLevel(event.target.value === "95" ? 95 : 80);
                }}
              >
                <option value="80">{formatPercent(80)}</option>
                <option value="95">{formatPercent(95)}</option>
              </select>
            )}
          </Field>
        </div>
        <label className="flex items-center gap-2 pb-2">
          <input
            type="checkbox"
            className="accent-observed"
            checked={allHistory}
            onChange={(event) => {
              setAllHistory(event.target.checked);
            }}
          />
          {t("Show all the history it learned from")}
        </label>
      </div>
      <Panel>
        <h2 className="px-5 py-4 text-lg font-semibold">
          {headline(series, crossing, forecast.horizon_days, series.model)}
        </h2>
        <div className="grid gap-px border-y border-line bg-line sm:grid-cols-2 lg:grid-cols-4">
          <StatTile
            label={t("Latest hour")}
            value={format(series.current)}
            note={share(series.current)}
          />
          <StatTile
            label={t("Capacity today")}
            value={capacity === null ? t("No data") : format(capacity)}
          />
          <StatTile
            label={t("Highest hour within {horizon}", { horizon })}
            value={format(series.peak)}
            note={share(series.peak)}
          />
          <StatTile
            label={t("Growth per day")}
            value={formatGrowth(series.growth_per_day, series.unit)}
            note={growthNote(series)}
          />
        </div>
        <ForecastChartPanel
          forecast={forecast}
          series={series}
          thresholdPct={threshold}
          level={level}
          allHistory={allHistory}
        />
      </Panel>
      <Warnings items={[...forecast.warnings, ...series.warnings]} />
      {series.selection && (
        <Panel title={t("Why {label}", { label: MODELS[series.model].label })}>
          <p className="max-w-3xl px-5 pt-4">{tm(series.selection.reason)}</p>
          <p className="px-5 pt-1 pb-4 text-sm text-muted">
            {t("{value}. Each metric can get another model.", {
              value: EVIDENCE[series.selection.evidence],
            })}
          </p>
        </Panel>
      )}
      {series.accuracy && <AccuracyPanel series={series} accuracy={series.accuracy} />}
      {series.without_events && (
        <EventsPanel
          series={series}
          plain={series.without_events}
          threshold={threshold}
          forecast={forecast}
        />
      )}
      {series.crossings.length > 0 && <Thresholds forecast={forecast} series={series} />}
      <Nodes forecast={forecast} />
      <Panel title={t("How it was calculated")}>
        <Facts
          items={[
            [t("Model"), MODELS[series.model].label],
            [t("Chosen"), forecast.model === "auto" ? choiceLabel("auto") : t("By hand")],
            [t("Data source"), <SourceLabel key="source" dataset={forecast.dataset} />],
            [t("Dataset"), forecast.dataset.name],
            [t("Calculated"), formatTime(forecast.created_at)],
            [t("Learned from"), formatTime(forecast.training_start)],
            [t("Learned until"), formatTime(forecast.origin)],
            [t("Hours measured"), formatPercent(series.coverage_pct)],
            [t("Horizon"), horizon],
          ]}
        />
        <p className="border-t border-line px-5 py-4 text-sm text-muted">
          <Rich
            text={t(
              "It continues the pattern of the past. An unregistered migration or another lasting step in the history looks like growth, and the prediction interval covers neither such steps in the future nor errors in the stated size of planned events. How well the models did on past data is shown under <a>model performance</a>.",
            )}
          >
            {(marked) => (
              <Link to={`/models?cluster=${forecast.cluster_id}`} className="underline">
                {marked}
              </Link>
            )}
          </Rich>
        </p>
      </Panel>
    </div>
  );
}

export function ForecastResult({ id, ...props }: Omit<ResultProps, "forecast"> & { id: string }) {
  const query = useForecast(id);
  return (
    <QueryView query={query} label={t("Loading forecast")}>
      {(forecast) => <Result forecast={forecast} {...props} />}
    </QueryView>
  );
}
