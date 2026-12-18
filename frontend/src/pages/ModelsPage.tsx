import { type ReactNode, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { JobProgress } from "../components/JobList";
import { LinePanel } from "../components/LinePanel";
import { Page, Panel } from "../components/Page";
import { EmptyState, QueryView } from "../components/QueryState";
import {
  ActionError,
  Button,
  buttonClass,
  Facts,
  Field,
  RowHeader,
  SourceLabel,
  Table,
} from "../components/ui";
import { WithCluster } from "../components/WithCluster";
import {
  useBacktest,
  useBacktests,
  useBacktestScores,
  useDeleteBacktest,
  useStartBacktest,
} from "../hooks/useBacktests";
import { isActive, useJobs } from "../hooks/useJobs";
import type {
  Backtest,
  BacktestScores,
  BacktestSummary,
  Cluster,
  ForecastModel,
  ModelScore,
  Unit,
} from "../types/api";
import { EVIDENCE, FORECAST_METRICS, formatDays, metricLabel, MODELS } from "../utils/forecast";
import { formatCount, formatPercent, formatTime, formatRatio } from "../utils/format";
import {
  comparisonLines,
  errorLines,
  formatError,
  HORIZONS,
  horizonText,
  selectionOf,
  testsText,
} from "../utils/performance";
import { t, tm } from "../i18n";

const percent = (value: number | null) => (value === null ? t("None") : formatPercent(value));
const ratio = (value: number | null) => (value === null ? t("None") : formatRatio(value));

function StartTest({ cluster, picker }: { cluster: Cluster; picker: ReactNode }) {
  const [useEvents, setUseEvents] = useState(true);
  const start = useStartBacktest();
  const { data: jobs } = useJobs();
  const own = jobs?.filter(
    ({ type, subject }) => type === "backtest" && subject === cluster.cluster_id,
  );
  const running = own?.filter(isActive) ?? [];
  const started = own?.find(({ id }) => id === start.data?.id);
  return (
    <Panel title={t("Test the models")}>
      <div className="space-y-4 p-5">
        <div className="flex flex-wrap items-end gap-4">
          {picker}
          <Button
            variant="primary"
            disabled={start.isPending || running.length > 0}
            onClick={() => {
              start.mutate({ cluster_id: cluster.cluster_id, use_events: useEvents });
            }}
          >
            {t("Start test")}
          </Button>
        </div>
        <label className="flex gap-2">
          <input
            type="checkbox"
            className="accent-observed"
            checked={useEvents}
            onChange={(event) => {
              setUseEvents(event.target.checked);
            }}
          />
          {t("Tell the models about registered events that had started before each test")}
        </label>
        <p className="max-w-3xl text-sm text-muted">
          {t(
            "Every model forecasts from up to 24 days in the past, sees only what was measured before that day, and is compared with what followed. It takes from under a minute to several minutes, depending on the length of the history.",
          )}
        </p>
        <ActionError error={start.error} />
        {started?.status === "failed" && (
          <ActionError error={new Error(started.error ?? t("The test failed."))} />
        )}
        {running.map((job) => (
          <JobProgress key={job.id} job={job} />
        ))}
      </div>
    </Panel>
  );
}

const SCORE_COLUMNS = [
  t("Model"),
  t("Average error"),
  "WAPE",
  "RMSE",
  "MAPE",
  "MASE",
  t("Bias"),
  t("In 80%"),
  t("In 95%"),
];

function ScoreTable({
  scores,
  chosen,
}: {
  scores: BacktestScores;
  chosen: ForecastModel | undefined;
}) {
  const { models, unit } = scores;
  return (
    <Panel title={t("Comparison of the models")}>
      <Table label={t("Errors by model")} columns={SCORE_COLUMNS}>
        {models.map((score) => (
          <tr key={score.model} className="whitespace-nowrap tabular-nums">
            <RowHeader>
              {MODELS[score.model].label}
              {score.model === chosen && (
                <span className="font-normal text-muted"> {t("(chosen)")}</span>
              )}
            </RowHeader>
            <td>{formatError(score.mae, unit)}</td>
            <td>{percent(score.wape)}</td>
            <td>{formatError(score.rmse, unit)}</td>
            <td>{percent(score.mape)}</td>
            <td>{ratio(score.mase)}</td>
            <td>{formatError(score.bias, unit)}</td>
            <td>{percent(score.coverage_80)}</td>
            <td>{percent(score.coverage_95)}</td>
          </tr>
        ))}
      </Table>
      <p className="border-t border-line px-5 py-4 text-sm text-muted">
        {t(
          "WAPE is the sum of all errors as a share of the sum of all measurements; it says nothing about how certain a forecast is. MASE below 1 is better than repeating the last week was in the past. A positive bias means the forecasts were too high. The intervals should contain about 80% and 95% of the measurements; a forecast widens those that contained less. “None” means that a test had too little history for an interval, or that an error cannot be divided by a measurement of zero.",
        )}
      </p>
    </Panel>
  );
}

function ErrorDistribution({ models, unit }: { models: ModelScore[]; unit: Unit }) {
  return (
    <Panel title={t("Distribution of hourly errors")}>
      <Table
        label={t("Distribution of hourly errors")}
        columns={[t("Model"), "5%", "25%", t("Median"), "75%", "95%", t("Day to day correlation")]}
      >
        {models.map((score) => (
          <tr key={score.model} className="whitespace-nowrap tabular-nums">
            <RowHeader>{MODELS[score.model].label}</RowHeader>
            {score.quantiles.map((value, index) => (
              <td key={index}>{formatError(value, unit)}</td>
            ))}
            <td>{ratio(score.autocorrelation)}</td>
          </tr>
        ))}
      </Table>
      <p className="border-t border-line px-5 py-4 text-sm text-muted">
        {t(
          "Forecast minus measurement: 5% of the hours had a lower error than the first column. A correlation near 1 means that a forecast that is wrong stays wrong in the same direction.",
        )}
      </p>
    </Panel>
  );
}

function TrainingWindows({ scores }: { scores: BacktestScores }) {
  const { training_windows: rows, unit } = scores;
  const [first] = rows;
  return (
    <Panel title={t("How much history helps")}>
      {first ? (
        <>
          <Table
            label={t("Errors by training window")}
            columns={[
              t("Model"),
              t("Learned from"),
              t("Average error"),
              "WAPE",
              t("In 80%"),
              t("In 95%"),
            ]}
          >
            {rows.map((score) => (
              <tr
                key={`${score.model} ${String(score.training_days)}`}
                className="whitespace-nowrap tabular-nums"
              >
                <RowHeader>{MODELS[score.model].label}</RowHeader>
                <td>{formatDays(score.training_days ?? 0)}</td>
                <td>{formatError(score.mae, unit)}</td>
                <td>{percent(score.wape)}</td>
                <td>{percent(score.coverage_80)}</td>
                <td>{percent(score.coverage_95)}</td>
              </tr>
            ))}
          </Table>
          <p className="border-t border-line px-5 py-4 text-sm text-muted">
            {t(
              "All on the same {first} with {observations} hourly measurements, so these errors differ from the table above. More history is not always better: older data can come from another way of working.",
              { first: testsText(first), observations: formatCount(first.observations) },
            )}
          </p>
        </>
      ) : (
        <EmptyState title={t("Not enough history to compare")}>
          {t("At least two weeks to learn from, plus three tests of this length, are needed.")}
        </EmptyState>
      )}
    </Panel>
  );
}

function Scores({ scores, backtest }: { scores: BacktestScores; backtest: Backtest }) {
  const { metric_name: metric, horizon_days: horizon, models, unit } = scores;
  const chosen = selectionOf(backtest, metric, horizon)?.model;
  const [picked, setPicked] = useState<ForecastModel>();
  const shown = models.find(({ model }) => model === (picked ?? chosen)) ?? models[0];
  const compared = useMemo(() => shown && comparisonLines(shown, horizon), [shown, horizon]);
  const errors = useMemo(() => errorLines(models), [models]);
  if (!shown || !compared) return null;
  return (
    <>
      <ScoreTable scores={scores} chosen={chosen} />
      <div className="w-64">
        <Field label={t("Model in the chart")}>
          {(props) => (
            <select
              {...props}
              value={shown.model}
              onChange={(event) => {
                setPicked(event.target.value as ForecastModel);
              }}
            >
              {models.map(({ model }) => (
                <option key={model} value={model}>
                  {MODELS[model].label}
                </option>
              ))}
            </select>
          )}
        </Field>
      </div>
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <LinePanel
          title={t("Predicted and measured")}
          note={t(
            "Each point is the average of one day. The forecast was made {horizon} before the end of that day.",
            { horizon: horizonText(horizon) },
          )}
          unit={unit}
          {...compared}
        />
        <LinePanel
          title={t("Error of each test")}
          note={t("Average error over {horizon}, by the day on which the forecast was made.", {
            horizon: horizonText(horizon),
          })}
          unit={unit}
          {...errors}
        />
      </div>
      <ErrorDistribution models={models} unit={unit} />
      <TrainingWindows scores={scores} />
    </>
  );
}

function Result({ backtest }: { backtest: Backtest }) {
  const [search, setSearch] = useSearchParams();
  const tested = FORECAST_METRICS.filter((metric) => metric in backtest.coverage);
  const metric = tested.find((name) => name === search.get("metric")) ?? tested[0] ?? "";
  const wanted = Number(search.get("horizon"));
  const horizon = HORIZONS.includes(wanted) ? wanted : 7;
  const query = useBacktestScores(backtest.id, metric, horizon);
  const selection = selectionOf(backtest, metric, horizon);
  const change = (name: string, value: string) => {
    setSearch(
      (previous) => {
        const next = new URLSearchParams(previous);
        next.set(name, value);
        return next;
      },
      { replace: true },
    );
  };
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end gap-4">
        <div className="w-56">
          <Field label={t("Metric")}>
            {(props) => (
              <select
                {...props}
                value={metric}
                onChange={(event) => {
                  change("metric", event.target.value);
                }}
              >
                {tested.map((name) => (
                  <option key={name} value={name}>
                    {metricLabel(name)}
                  </option>
                ))}
              </select>
            )}
          </Field>
        </div>
        <div className="w-64">
          <Field label={t("Forecast horizon")}>
            {(props) => (
              <select
                {...props}
                value={horizon}
                onChange={(event) => {
                  change("horizon", event.target.value);
                }}
              >
                {HORIZONS.map((days) => {
                  const evidence = selectionOf(backtest, metric, days)?.evidence ?? "none";
                  return (
                    <option key={days} value={days}>
                      {horizonText(days)}
                      {evidence !== "sufficient" && ` (${EVIDENCE[evidence].toLowerCase()})`}
                    </option>
                  );
                })}
              </select>
            )}
          </Field>
        </div>
      </div>
      {selection && (
        <Panel>
          <div className="p-5">
            <h2 className="text-lg font-semibold">
              {selection.evidence === "none"
                ? t("Forecasts {horizon} ahead cannot be tested yet", {
                    horizon: horizonText(horizon),
                  })
                : t("{label} for {horizon} ahead", {
                    label: MODELS[selection.model].label,
                    horizon: horizonText(horizon),
                  })}
            </h2>
            <p className="mt-1 max-w-3xl">
              {selection.evidence === "none"
                ? t(
                    "Testing needs three weeks to learn from and {horizon} to compare with. Until then such a forecast is unproven.",
                    { horizon: horizonText(horizon) },
                  )
                : tm(selection.reason)}
            </p>
            {selection.evidence === "limited" && (
              <p className="mt-1 max-w-3xl text-muted">
                {t(
                  "These are few tests, or tests that mostly cover the same days, so the choice may change with more history.",
                )}
              </p>
            )}
          </div>
        </Panel>
      )}
      {selection?.evidence !== "none" && (
        <QueryView query={query} label={t("Loading errors")}>
          {(scores) => (
            <div
              className={`space-y-6 transition-opacity ${query.isPlaceholderData ? "opacity-50" : ""}`}
            >
              <Scores
                key={`${scores.metric_name} ${String(scores.horizon_days)}`}
                scores={scores}
                backtest={backtest}
              />
              <Panel title={t("How it was tested")}>
                <Facts
                  items={[
                    [t("Data source"), <SourceLabel key="source" dataset={backtest.dataset} />],
                    [t("Dataset"), backtest.dataset.name],
                    [t("Tested"), formatTime(backtest.created_at)],
                    [t("History from"), formatTime(backtest.data_start)],
                    [t("History to"), formatTime(backtest.data_end)],
                    [t("Hours measured"), percent(backtest.coverage[metric] ?? null)],
                    [t("Tests"), scores.models[0] ? testsText(scores.models[0]) : t("None")],
                    [t("Hourly comparisons"), formatCount(scores.models[0]?.observations ?? 0)],
                    [
                      t("Events"),
                      backtest.events.length > 0 ? backtest.events.join(", ") : t("None"),
                    ],
                  ]}
                />
                <p className="border-t border-line px-5 py-4 text-sm text-muted">
                  {t(
                    "These are errors of the past. A forecast can be worse when something happens that the history does not contain. The chosen model was picked on the same tests, so its error is slightly optimistic.",
                  )}
                  {backtest.dataset.kind === "synthetic" &&
                    ` ${t("Good results on synthetic data do not show how well the models work on a real cluster.")}`}
                </p>
              </Panel>
            </div>
          )}
        </QueryView>
      )}
    </div>
  );
}

function StoredTests({
  tests,
  selected,
  onSelect,
}: {
  tests: BacktestSummary[];
  selected: string;
  onSelect: (id: string) => void;
}) {
  const remove = useDeleteBacktest();
  return (
    <Panel title={t("Stored tests")}>
      <Table
        label={t("Stored tests")}
        columns={[t("Tested"), t("History to"), t("Events"), t("Actions")]}
      >
        {tests.map((item) => {
          const time = formatTime(item.created_at);
          const shown = item.id === selected;
          return (
            <tr key={item.id} className="tabular-nums">
              <RowHeader>{time}</RowHeader>
              <td>{formatTime(item.data_end)}</td>
              <td>{item.events.length > 0 ? item.events.join(", ") : t("None")}</td>
              <td>
                <div className="flex gap-2">
                  <Button
                    aria-label={t("Show test of {time}", { time })}
                    disabled={shown}
                    onClick={() => {
                      onSelect(item.id);
                    }}
                  >
                    {shown ? t("Shown") : t("Show")}
                  </Button>
                  <Button
                    aria-label={t("Delete test of {time}", { time })}
                    disabled={remove.isPending}
                    onClick={() => {
                      remove.mutate(item.id, {
                        onSuccess: () => {
                          if (shown) onSelect("");
                        },
                      });
                    }}
                  >
                    {t("Delete")}
                  </Button>
                </div>
              </td>
            </tr>
          );
        })}
      </Table>
      {remove.error && (
        <div className="px-5 py-3">
          <ActionError error={remove.error} />
        </div>
      )}
    </Panel>
  );
}

function StoredResult({ id }: { id: string }) {
  const query = useBacktest(id);
  return (
    <QueryView query={query} label={t("Loading test")}>
      {(backtest) => <Result backtest={backtest} />}
    </QueryView>
  );
}

function Performance({ cluster, picker }: { cluster: Cluster; picker: ReactNode }) {
  const stored = useBacktests(cluster.cluster_id);
  const [selected, setSelected] = useState("");
  return (
    <div className="space-y-6">
      <StartTest cluster={cluster} picker={picker} />
      <QueryView query={stored} label={t("Loading tests")}>
        {({ items }) => {
          const id = items.find((item) => item.id === selected)?.id ?? items[0]?.id;
          if (!id) {
            return (
              <Panel>
                <EmptyState title={t("No test yet")}>
                  {t(
                    "Start one above to see how far the forecasts of this cluster can be trusted. It needs at least 22 days of history.",
                  )}
                </EmptyState>
              </Panel>
            );
          }
          return (
            <>
              <StoredResult key={id} id={id} />
              <StoredTests tests={items} selected={id} onSelect={setSelected} />
            </>
          );
        }}
      </QueryView>
    </div>
  );
}

export function ModelsPage() {
  return (
    <Page
      title={t("Model performance")}
      description={t("How well each forecasting model predicted measurements it had not seen.")}
      actions={
        <Link to="/forecast" className={buttonClass()}>
          {t("Forecast")}
        </Link>
      }
    >
      <WithCluster purpose={t("Models are tested on stored history.")}>
        {(cluster, picker) => (
          <Performance key={cluster.cluster_id} cluster={cluster} picker={picker} />
        )}
      </WithCluster>
    </Page>
  );
}
