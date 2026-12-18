import type { Backtest, ForecastModel, ModelScore, Unit } from "../types/api";
import { type ChartLine, SERIES_COLORS, UNITS } from "./charts";
import { MODELS, withUnit } from "./forecast";
import { locale, plural, t } from "../i18n";

export const HORIZONS = [1, 7, 14, 30, 60, 90];

export const horizonText = (days: number) =>
  days === 1 ? t("24 hours") : t("{count} days", { count: days });

/** The order of the table, which also gives every model its colour. */
const ORDER = Object.keys(MODELS) as ForecastModel[];
const colorOf = (model: ForecastModel) =>
  SERIES_COLORS[ORDER.indexOf(model) % SERIES_COLORS.length] ?? "--series-1";

const line = (
  name: string,
  color: ChartLine["color"],
  values: ChartLine["values"],
  dashed = false,
): ChartLine => ({ name, color, dashed, values, statistics: null });

/** Every test at the last day it predicted: what was expected then, and what was measured. */
export function comparisonLines(score: ModelScore, horizonDays: number) {
  return {
    timestamps: score.tests.map(({ last_day }) => last_day),
    lines: [
      line(
        t("Measured"),
        "--observed",
        score.tests.map(({ actual }) => actual),
      ),
      line(
        t("Predicted {horizon_days} before", { horizon_days: horizonText(horizonDays) }),
        "--forecast",
        score.tests.map(({ predicted }) => predicted),
      ),
    ],
  };
}

/** Mean absolute error of every test, by the day the forecast was made. */
export function errorLines(scores: ModelScore[]) {
  return {
    timestamps: scores[0]?.tests.map(({ origin }) => origin) ?? [],
    lines: scores.map(({ model, tests }) =>
      line(
        MODELS[model].label,
        colorOf(model),
        tests.map(({ mae }) => mae),
      ),
    ),
  };
}

const significant = new Intl.NumberFormat(locale, { maximumSignificantDigits: 3 });

/** Errors with enough digits to compare models. */
export function formatError(value: number, unit: Unit): string {
  const size = Math.abs(value);
  const text =
    unit === "bytes" ? UNITS.bytes.format(size) : withUnit(significant.format(size), unit);
  return value < 0 ? `−${text}` : text;
}

export const selectionOf = (backtest: Backtest, metric: string, horizonDays: number) =>
  backtest.selections.find(
    ({ metric_name, horizon_days }) => metric_name === metric && horizon_days === horizonDays,
  );

/** How many tests there were, and how many of them do not share measurements. */
export function testsText({ windows, independent }: ModelScore): string {
  if (independent >= windows) return t("{windows} tests", { windows: String(windows) });
  return plural(
    independent,
    "{windows} overlapping tests, worth about {count} separate one",
    "{windows} overlapping tests, worth about {count} separate ones",
    { windows },
  );
}
