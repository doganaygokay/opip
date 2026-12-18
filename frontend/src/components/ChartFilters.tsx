import { Download } from "lucide-react";
import type { ReactNode } from "react";
import type { useChartFilters } from "../hooks/useHistory";
import { api } from "../services/api";
import type { HistorySelection } from "../types/api";
import { buttonClass, Field } from "./ui";
import { t } from "../i18n";

const RANGES = [
  ["1", t("Last 24 hours")],
  ["7", t("Last 7 days")],
  ["30", t("Last 30 days")],
  ["90", t("Last 90 days")],
  ["365", t("Last 365 days")],
  ["all", t("All data")],
  ["custom", t("Between two dates")],
];

interface ChartFiltersProps {
  filters: ReturnType<typeof useChartFilters>;
  /** Measurements offered as CSV. */
  exported?: HistorySelection | null;
  /** More filters of the page. */
  children?: ReactNode;
}

/** One row of filters that applies to every chart below it. */
export function ChartFilters({ filters, exported, children }: ChartFiltersProps) {
  const { range, from, to, period, statistic, change } = filters;
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-end gap-4">
        <div className="w-48">
          <Field label={t("Period")}>
            {(props) => (
              <select
                {...props}
                value={RANGES.some(([value]) => value === range) ? range : "30"}
                onChange={(event) => {
                  change({ range: event.target.value });
                }}
              >
                {RANGES.map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            )}
          </Field>
        </div>
        {range === "custom" &&
          (
            [
              ["from", t("First day"), from],
              ["to", t("Last day"), to],
            ] as const
          ).map(([name, label, value]) => (
            <div key={name} className="w-40">
              <Field label={label}>
                {(props) => (
                  <input
                    type="date"
                    {...props}
                    value={value}
                    onChange={(event) => {
                      change({ [name]: event.target.value });
                    }}
                  />
                )}
              </Field>
            </div>
          ))}
        {children}
        <div className="w-40">
          <Field label={t("Long periods show")}>
            {(props) => (
              <select
                {...props}
                value={statistic}
                onChange={(event) => {
                  change({ show: event.target.value === "average" ? "" : event.target.value });
                }}
              >
                <option value="average">{t("Averages")}</option>
                <option value="maximum">{t("Highest values")}</option>
                <option value="minimum">{t("Lowest values")}</option>
              </select>
            )}
          </Field>
        </div>
        {exported && (
          <a href={api.exportUrl(exported)} download className={`${buttonClass()} py-2`}>
            <Download className="size-4" aria-hidden="true" />
            {t("Export CSV")}
          </a>
        )}
      </div>
      <p className="text-sm text-muted">
        {period === null
          ? t("Choose a first day and a last day that is not earlier.")
          : range !== "custom" && range !== "all" && t("Counted back from the newest data.")}
      </p>
    </div>
  );
}
