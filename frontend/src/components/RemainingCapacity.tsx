import { type ReactNode, useEffect, useState } from "react";
import { Facts, Field, RowHeader, Table } from "./ui";
import { useRemainingCapacities, useRemainingCapacity } from "../hooks/useGrowth";
import type {
  CapacityKind,
  CapacityResource,
  CapacityResourceResult,
  ClusterSummary,
  RemainingParams,
  RemainingView,
} from "../types/api";
import { UNITS } from "../utils/charts";
import { formatCores, formatCount, formatCoverage, formatDate, formatTime } from "../utils/format";
import {
  CAPACITY_RESOURCE_LABELS,
  cellText,
  DEFAULT_INPUTS,
  explanation,
  groupLowest,
  KIND_LABELS,
  MATURITY_MAX,
  parseRemaining,
  percentText,
  problemText,
  reasons,
  REMAINING_DEFAULTS,
  type RemainingInputs,
  scenarioOf,
  WINDOW_MAX,
} from "../utils/remaining";
import { plural, t } from "../i18n";

const KINDS: CapacityKind[] = ["request", "usage", "limit"];
const RESOURCES: CapacityResource[] = ["cpu", "memory", "pods"];
// Typing 30 sends no request for 3 first.
const SETTLE_MS = 400;

/** The settings of one table: what was typed, the checked values once typing settles, and errors. */
export function useRemainingSettings() {
  const [inputs, setInputs] = useState<RemainingInputs>(DEFAULT_INPUTS);
  const parsed = parseRemaining(inputs);
  const [settled, setSettled] = useState<RemainingParams | null>(REMAINING_DEFAULTS);
  const key = JSON.stringify(parsed.values);
  useEffect(() => {
    const timer = setTimeout(() => {
      setSettled(JSON.parse(key) as RemainingParams | null);
    }, SETTLE_MS);
    return () => {
      clearTimeout(timer);
    };
  }, [key]);
  const [kind, setKind] = useState<CapacityKind>("request");
  const [selected, setSelected] = useState<string | null>(null);
  return {
    inputs,
    setInputs,
    errors: parsed.errors,
    params: settled,
    kind,
    setKind,
    selected,
    setSelected,
  };
}

export type RemainingSettings = ReturnType<typeof useRemainingSettings>;

export function RemainingHeader({ settings }: { settings: RemainingSettings }) {
  return (
    <span className="flex items-center gap-2">
      {t("Remaining NS capacity")}
      <select
        aria-label={t("Calculation for remaining NS capacity")}
        className="rounded border border-line bg-surface px-1.5 py-0.5 text-sm font-normal text-ink"
        value={settings.kind}
        onChange={(event) => {
          settings.setKind(event.target.value as CapacityKind);
        }}
      >
        {KINDS.map((kind) => (
          <option key={kind} value={kind}>
            {KIND_LABELS[kind]}
          </option>
        ))}
      </select>
    </span>
  );
}

export function RemainingCell({
  summary,
  settings,
  active,
}: {
  summary: ClusterSummary;
  settings: RemainingSettings;
  active: boolean;
}) {
  const query = useRemainingCapacity(summary.cluster_id, settings.params, summary.dataset !== null);
  if (!summary.dataset) return <span className="text-muted">{t("No data")}</span>;
  if (settings.params === null)
    return <span className="text-muted">{t("Check the settings")}</span>;
  if (query.isError) return <span className="text-bad">{t("Not calculated")}</span>;
  if (!query.data) return <span className="text-muted">{t("Calculating…")}</span>;

  return (
    <button
      type="button"
      aria-pressed={active}
      title={reasons(query.data, settings.kind).join(" ")}
      className={`text-left tabular-nums underline-offset-4 hover:underline ${
        active ? "font-semibold text-observed" : ""
      }`}
      onClick={() => {
        settings.setSelected(summary.cluster_id);
      }}
    >
      {cellText(query.data, settings.kind)}
      {query.isFetching && query.isPlaceholderData && (
        <span className="block text-xs font-normal text-muted">{t("Updating…")}</span>
      )}
    </button>
  );
}

/** The lowest result of the clusters of an active-active group: what the group can still take. */
export function GroupRemainingRow({
  summaries,
  settings,
  columns,
}: {
  summaries: ClusterSummary[];
  settings: RemainingSettings;
  columns: number;
}) {
  const withData = summaries.filter((summary) => summary.dataset !== null);
  const queries = useRemainingCapacities(
    withData.map((summary) => summary.cluster_id),
    settings.params,
  );
  const lowest =
    settings.params === null
      ? null
      : groupLowest(
          withData.map((summary, index) => ({
            name: summary.display_name,
            view: queries[index]?.data,
          })),
          settings.kind,
        );
  let value: ReactNode;
  if (withData.length < summaries.length) {
    value = <span className="text-muted">{t("Not every cluster has data")}</span>;
  } else if (lowest === null) {
    value = <span className="text-muted">{t("Check the settings")}</span>;
  } else if (queries.some((query) => query.isError)) {
    value = <span className="text-bad">{t("Not calculated")}</span>;
  } else if (lowest.state === "waiting") {
    value = <span className="text-muted">{t("Calculating…")}</span>;
  } else if (lowest.state === "unknown") {
    value = (
      <>
        <p className="font-medium">{t("Insufficient data")}</p>
        <p className="mt-1 text-sm text-muted">
          {t("No number for {clusters}", { clusters: lowest.clusters.join(", ") })}
        </p>
      </>
    );
  } else {
    value = (
      <>
        <p className="font-semibold tabular-nums">
          {plural(
            lowest.groups,
            "{count} group (≈{namespaces} NS)",
            "{count} groups (≈{namespaces} NS)",
            {
              namespaces: formatCount(lowest.namespaces),
            },
          )}
        </p>
        <p className="mt-1 text-sm text-muted">
          {plural(lowest.clusters.length, "Bottleneck: {clusters}", "Bottlenecks: {clusters}", {
            clusters: lowest.clusters.join(", "),
          })}
        </p>
      </>
    );
  }
  return (
    <tr className="border-t-2 border-line bg-observed/5 align-top">
      <RowHeader>{t("Whole group")}</RowHeader>
      <td colSpan={columns - 2} className="px-5 py-3 text-sm text-muted">
        {t(
          "A new application runs in every cluster of the group, so the group can take only what the cluster with the least room can.",
        )}
      </td>
      <td className="px-5 py-3">{value}</td>
    </tr>
  );
}

function amount(item: CapacityResourceResult, value: number | null): string {
  return value === null ? t("Unknown") : UNITS[item.unit].format(value);
}

function Comparison({ view }: { view: RemainingView }) {
  const measures: [string, (item: CapacityResourceResult) => string][] = [
    [t("Average of a mature group"), (item) => amount(item, item.average)],
    [t("Extra need of new groups"), (item) => amount(item, item.extra)],
    [t("Allocatable"), (item) => amount(item, item.allocatable)],
    [t("Budget after the safety margin"), (item) => amount(item, item.budget)],
    [t("Current load"), (item) => amount(item, item.load)],
    [
      t("Remaining budget"),
      (item) =>
        item.remaining !== null && item.remaining < 0
          ? t("{amount} short", { amount: amount(item, -item.remaining) })
          : amount(item, item.remaining),
    ],
    [
      t("Groups that fit"),
      (item) =>
        item.fits === null
          ? problemText(`${item.problem ?? ""}:${item.resource}`)
          : formatCount(item.fits),
    ],
  ];
  return (
    <Table
      label={t("Remaining capacity by calculation")}
      columns={[t("Resource and value"), ...KINDS.map((kind) => KIND_LABELS[kind])]}
    >
      {RESOURCES.flatMap((resource) =>
        measures.map(([label, show]) => (
          <tr key={`${resource}-${label}`} className="tabular-nums">
            <RowHeader>
              {CAPACITY_RESOURCE_LABELS[resource]}: {label}
            </RowHeader>
            {KINDS.map((kind) => {
              const item = scenarioOf(view, kind)?.resources.find(
                (row) => row.resource === resource,
              );
              return <td key={kind}>{item ? show(item) : t("Unknown")}</td>;
            })}
          </tr>
        )),
      )}
      <tr className="tabular-nums">
        <RowHeader>{t("Result")}</RowHeader>
        {KINDS.map((kind) => (
          <td key={kind} className="font-medium">
            {cellText(view, kind)}
          </td>
        ))}
      </tr>
      <tr>
        <RowHeader>{t("Limited by")}</RowHeader>
        {KINDS.map((kind) => {
          const found = scenarioOf(view, kind);
          return (
            <td key={kind}>
              {found && found.limited_by.length > 0
                ? found.limited_by.map((resource) => CAPACITY_RESOURCE_LABELS[resource]).join(", ")
                : (found?.problems.map(problemText).join(" ") ?? t("Unknown"))}
            </td>
          );
        })}
      </tr>
    </Table>
  );
}

function Profile({ view }: { view: RemainingView }) {
  return (
    <details className="border-t border-line">
      <summary className="cursor-pointer px-5 py-3 font-medium">{t("Reference profile")}</summary>
      <Table
        label={t("Reference profile")}
        columns={[
          t("Value"),
          t("Mean of the mature groups"),
          t("Groups"),
          t("Hours of data"),
          t("Coverage"),
        ]}
      >
        {view.profile.map((item) => {
          const unit =
            item.resource === "cpu" ? "cores" : item.resource === "memory" ? "bytes" : "count";
          return (
            <tr key={`${item.kind}-${item.resource}`} className="tabular-nums">
              <RowHeader>
                {item.resource === "pods"
                  ? CAPACITY_RESOURCE_LABELS.pods
                  : `${CAPACITY_RESOURCE_LABELS[item.resource]} ${KIND_LABELS[item.kind]}`}
              </RowHeader>
              <td>{item.mean === null ? t("Insufficient data") : UNITS[unit].format(item.mean)}</td>
              <td>{formatCount(item.groups)}</td>
              <td>{formatCount(item.samples)}</td>
              <td>{item.coverage === null ? t("Unknown") : formatCoverage(item.coverage * 100)}</td>
            </tr>
          );
        })}
      </Table>
    </details>
  );
}

function YoungGroups({ view }: { view: RemainingView }) {
  if (view.young_groups.length === 0) return null;
  return (
    <details className="border-t border-line">
      <summary className="cursor-pointer px-5 py-3 font-medium">
        {t("New groups ({count})", { count: formatCount(view.young_groups.length) })}
      </summary>
      <Table label={t("New groups")} columns={[t("Group"), t("Opened"), t("Age"), t("Namespaces")]}>
        {view.young_groups.map((group) => (
          <tr key={group.name} className="tabular-nums">
            <RowHeader>{group.name}</RowHeader>
            <td className="whitespace-nowrap">{formatDate(group.opened)}</td>
            <td>{plural(Math.floor(group.age_days), "{count} day", "{count} days")}</td>
            <td>{formatCount(group.namespaces)}</td>
          </tr>
        ))}
      </Table>
    </details>
  );
}

function Details({ view, name, kind }: { view: RemainingView; name: string; kind: CapacityKind }) {
  const sentences = explanation(view, kind);

  const short = view.used_days !== null && view.used_days < view.window_days;
  return (
    <>
      <div className="space-y-1 px-5 py-3 text-sm" aria-live="polite">
        <p className="font-medium">
          {t("{cluster}, {kind} calculation", { cluster: name, kind: KIND_LABELS[kind] })}
        </p>
        {sentences ? (
          <p>{sentences.join(" ")}</p>
        ) : (
          <p>
            {t("Insufficient data")}: {reasons(view, kind).join(" ")}
          </p>
        )}
        {kind === "limit" && (
          <p className="text-muted">
            {t(
              "Limits added up can exceed capacity without stopping new pods: the scheduler places pods by their requests.",
            )}
          </p>
        )}
        <p className="text-muted">
          {t(
            "A planning estimate from cluster totals; it does not promise that pods fit on a particular node.",
          )}
        </p>
      </div>
      {view.problems.length === 0 && (
        <>
          <Facts
            items={[
              [t("Mature groups"), formatCount(view.mature)],
              [t("New groups"), formatCount(view.young)],
              [
                t("Groups without a creation date"),
                view.unknown > 0
                  ? t("{count}, their load stays in the cluster total", {
                      count: formatCount(view.unknown),
                    })
                  : formatCount(0),
              ],
              [
                t("Namespaces per mature group"),
                view.namespaces_per_group === null
                  ? t("Unknown")
                  : formatCores(view.namespaces_per_group),
              ],
              [t("Safety margin"), percentText(view.safety_pct)],
              [
                t("Period of the average"),
                short && view.used_days !== null
                  ? t("{used} of {asked} days with data", {
                      used: formatCores(view.used_days),
                      asked: formatCount(view.window_days),
                    })
                  : plural(view.window_days, "Last {count} day", "Last {count} days"),
              ],
              [
                t("Values from the hour"),
                view.data_hour ? formatTime(view.data_hour) : t("Unknown"),
              ],
              [t("Groups with containers without limits"), formatCount(view.without_limits)],
            ]}
          />
          <Comparison view={view} />
          <Profile view={view} />
          <YoungGroups view={view} />
        </>
      )}
    </>
  );
}

function Settings({ settings }: { settings: RemainingSettings }) {
  const { inputs, setInputs, errors } = settings;
  const field = (key: keyof RemainingInputs, value: string) => {
    setInputs({ ...inputs, [key]: value });
  };
  return (
    <div className="grid gap-4 px-5 py-4 sm:grid-cols-3">
      <Field
        label={t("Group maturity (days)")}
        hint={t("Default: {value}", { value: formatCount(REMAINING_DEFAULTS.maturity_days) })}
        error={errors.maturity}
      >
        {(props) => (
          <input
            {...props}
            inputMode="numeric"
            placeholder={String(REMAINING_DEFAULTS.maturity_days)}
            value={inputs.maturity}
            max={MATURITY_MAX}
            onChange={(event) => {
              field("maturity", event.target.value);
            }}
          />
        )}
      </Field>
      <Field
        label={t("Average over the last (days)")}
        hint={t("Default: {value}", { value: formatCount(REMAINING_DEFAULTS.window_days) })}
        error={errors.window}
      >
        {(props) => (
          <input
            {...props}
            inputMode="numeric"
            placeholder={String(REMAINING_DEFAULTS.window_days)}
            value={inputs.window}
            max={WINDOW_MAX}
            onChange={(event) => {
              field("window", event.target.value);
            }}
          />
        )}
      </Field>
      <Field
        label={t("Safety margin (%)")}
        hint={t("Default: {value}", { value: formatCount(REMAINING_DEFAULTS.safety_pct) })}
        error={errors.safety}
      >
        {(props) => (
          <input
            {...props}
            inputMode="decimal"
            placeholder={String(REMAINING_DEFAULTS.safety_pct)}
            value={inputs.safety}
            onChange={(event) => {
              field("safety", event.target.value);
            }}
          />
        )}
      </Field>
    </div>
  );
}

/** Under the capacity table: the settings, the explanation of the chosen row and its details. */
export function RemainingSection({
  summaries,
  settings,
}: {
  summaries: ClusterSummary[];
  settings: RemainingSettings;
}) {
  const withData = summaries.filter((summary) => summary.dataset !== null);
  const chosen =
    withData.find((summary) => summary.cluster_id === settings.selected) ?? withData[0] ?? null;
  const query = useRemainingCapacity(chosen?.cluster_id ?? "", settings.params, chosen !== null);
  return (
    <section aria-label={t("Remaining NS capacity")} className="border-t border-line">
      <h3 className="px-5 pt-4 font-medium">{t("Remaining NS capacity")}</h3>
      <Settings settings={settings} />
      {chosen && query.data && (
        <Details view={query.data} name={chosen.display_name} kind={settings.kind} />
      )}
      {withData.length > 1 && (
        <p className="px-5 pb-3 text-sm text-muted">
          {t("Choose a value in the table to explain another cluster.")}
        </p>
      )}
    </section>
  );
}
