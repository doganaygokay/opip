/**
 * Remaining group capacity (ADR 017): settings, cell text and the explanation. The backend
 * calculates every number; this only checks the settings and turns results into text.
 */
import { plural, t } from "../i18n";
import type {
  CapacityKind,
  CapacityResource,
  CapacityResourceResult,
  CapacityScenario,
  RemainingParams,
  RemainingView,
} from "../types/api";
import { formatBytes, formatCores, formatCount, formatPercent, formatWholePercent } from "./format";

export const REMAINING_DEFAULTS: RemainingParams = {
  maturity_days: 30,
  window_days: 30,
  safety_pct: 20,
};
export const MATURITY_MAX = 3650;
export const WINDOW_MAX = 365;

export interface RemainingInputs {
  maturity: string;
  window: string;
  safety: string;
}

export const EMPTY_INPUTS: RemainingInputs = { maturity: "", window: "", safety: "" };
/** The fields start with the defaults written in; emptied, they still take them. */
export const DEFAULT_INPUTS: RemainingInputs = {
  maturity: String(REMAINING_DEFAULTS.maturity_days),
  window: String(REMAINING_DEFAULTS.window_days),
  safety: String(REMAINING_DEFAULTS.safety_pct),
};

export const KIND_LABELS: Record<CapacityKind, string> = {
  request: t("Request"),
  usage: t("Usage"),
  limit: t("Limit"),
};

export const CAPACITY_RESOURCE_LABELS: Record<CapacityResource, string> = {
  cpu: t("CPU"),
  memory: t("Memory"),
  pods: t("Pods"),
};

function days(text: string, fallback: number, max: number): number | string {
  const value = text.trim();
  if (value === "") return fallback;
  if (!/^\d+$/.test(value) || Number(value) < 1 || Number(value) > max) {
    return t("Enter a whole number of days from 1 to {max}.", { max: formatCount(max) });
  }
  return Number(value);
}

/** Empty fields take the defaults; 0 % is kept. Errors are per field, values only when all valid. */
export function parseRemaining(inputs: RemainingInputs): {
  values: RemainingParams | null;
  errors: Partial<Record<keyof RemainingInputs, string>>;
} {
  const errors: Partial<Record<keyof RemainingInputs, string>> = {};
  const maturity = days(inputs.maturity, REMAINING_DEFAULTS.maturity_days, MATURITY_MAX);
  const window = days(inputs.window, REMAINING_DEFAULTS.window_days, WINDOW_MAX);
  if (typeof maturity === "string") errors.maturity = maturity;
  if (typeof window === "string") errors.window = window;
  let safety = REMAINING_DEFAULTS.safety_pct;
  const text = inputs.safety.trim().replace(",", ".");
  if (text !== "") {
    const value = Number(text);
    if (!/^\d+(\.\d+)?$/.test(text) || value >= 100) {
      errors.safety = t("Enter a percentage from 0 up to, but not including, 100.");
    } else {
      safety = value;
    }
  }
  if (typeof maturity === "string" || typeof window === "string" || errors.safety) {
    return { values: null, errors };
  }
  return { values: { maturity_days: maturity, window_days: window, safety_pct: safety }, errors };
}

export const scenarioOf = (view: RemainingView, kind: CapacityKind) =>
  view.scenarios.find((item) => item.kind === kind);

/** The cell: "12 groups (≈42 NS)", or why there is no number. */
export function cellText(view: RemainingView, kind: CapacityKind): string {
  if (view.partial) return t("Not for a role limited to namespaces");
  const found = scenarioOf(view, kind);
  if (!found || found.groups === null || found.namespaces === null) return t("Insufficient data");
  return plural(
    found.groups,
    "{count} group (≈{namespaces} NS)",
    "{count} groups (≈{namespaces} NS)",
    {
      namespaces: formatCount(found.namespaces),
    },
  );
}

export function percentText(value: number): string {
  return Number.isInteger(value) ? formatWholePercent(value) : formatPercent(value);
}

/** Why a scenario has no number, one sentence per reason. */
export function problemText(code: string): string {
  const [reason, resource] = code.split(":") as [string, CapacityResource | undefined];
  const name = resource ? CAPACITY_RESOURCE_LABELS[resource] : "";
  switch (reason) {
    case "no_mature_groups":
      return t("No group is old enough for the reference yet.");
    case "no_reference":
      return t("{resource}: no mature group has a value in the period.", { resource: name });
    case "zero_average":
      return t("{resource}: the average of the mature groups is zero.", { resource: name });
    case "no_capacity":
      return t("{resource}: allocatable capacity is not measured.", { resource: name });
    case "no_load":
      return t("{resource}: the current load is not measured.", { resource: name });
    case "no_current":
      return t("{resource}: a new group has no current value.", { resource: name });
    case "undefined_limits":
      return t("{resource}: a new group has containers without limits.", { resource: name });
    case "partial_scope":
      return t("Your role sees only some namespaces, so the reference cannot be calculated.");
    case "no_data":
      return t("There are no namespace totals for this cluster yet.");
    default:
      return code;
  }
}

/** Why the chosen calculation has no number, as sentences. */
export function reasons(view: RemainingView, kind: CapacityKind): string[] {
  if (view.problems.length > 0) return view.problems.map(problemText);
  const codes = scenarioOf(view, kind)?.problems ?? [];
  if (view.mature === 0 && view.young === 0 && view.unknown > 0) {
    // Every group lacks a creation date: saying that they are too young would mislead.
    return [
      t("No group has a creation date yet."),
      ...codes
        .filter((code) => !code.startsWith("no_mature_groups") && !code.startsWith("no_reference"))
        .map(problemText),
    ];
  }
  return codes.map(problemText);
}

function joined(names: string[]): string {
  if (names.length <= 1) return names.join("");
  return t("{first} and {last}", {
    first: names.slice(0, -1).join(", "),
    last: names[names.length - 1] ?? "",
  });
}

function assumption(kind: CapacityKind, values: Record<string, string>): string {
  switch (kind) {
    case "request":
      return t(
        "In the Request calculation each new group is assumed to request {cpu} CPU cores and {memory} of memory on average, with {pods} pods and {namespaces} namespaces.",
        values,
      );
    case "usage":
      return t(
        "In the Usage calculation each new group is assumed to use {cpu} CPU cores and {memory} of memory on average, with {pods} pods and {namespaces} namespaces.",
        values,
      );
    case "limit":
      return t(
        "In the Limit calculation, a hypothetical case in which every defined limit is used at once, each new group is assumed to have limits of {cpu} CPU cores and {memory} of memory on average, with {pods} pods and {namespaces} namespaces.",
        values,
      );
  }
}

/** The explanation under the table, from the numbers of the calculation; null without them. */
export function explanation(view: RemainingView, kind: CapacityKind): string[] | null {
  const found: CapacityScenario | undefined = scenarioOf(view, kind);
  if (!found || found.groups === null || found.namespaces === null) return null;
  const average = (resource: CapacityResource) =>
    found.resources.find((item) => item.resource === resource)?.average ?? null;
  const cpu = average("cpu");
  const memory = average("memory");
  const pods = average("pods");
  if (cpu === null || memory === null || pods === null || view.namespaces_per_group === null) {
    return null;
  }
  const limiting = found.limited_by.map((resource) => CAPACITY_RESOURCE_LABELS[resource]);
  return [
    assumption(kind, {
      cpu: formatCores(cpu),
      memory: formatBytes(memory),
      pods: formatCores(pods),
      namespaces: formatCores(view.namespaces_per_group),
    }),
    t("Only groups at least {maturity} old are in the average of the last {window}.", {
      maturity: plural(view.maturity_days, "{count} day", "{count} days"),
      window: plural(view.window_days, "{count} day", "{count} days"),
    }),
    plural(
      found.groups,
      "After the expected extra need of the new groups and a {safety} safety margin, there is room for about {count} group ({namespaces} namespaces).",
      "After the expected extra need of the new groups and a {safety} safety margin, there is room for about {count} groups ({namespaces} namespaces).",
      { safety: percentText(view.safety_pct), namespaces: formatCount(found.namespaces) },
    ),
    limiting.length === 1
      ? t("{resource} limits the capacity.", { resource: joined(limiting) })
      : t("{resources} limit the capacity.", { resources: joined(limiting) }),
    ...matured(view, found),
  ];
}

function quantity(unit: CapacityResourceResult["unit"], value: number): string {
  if (unit === "cores") return t("{value} cores", { value: formatCores(value) });
  if (unit === "bytes") return formatBytes(value);
  return formatCount(value);
}

/**
 * Where each limiting resource stands once the young groups have grown to the average: the current
 * load plus their extra need, against what the cluster can allocate.
 */
function matured(view: RemainingView, found: CapacityScenario): string[] {
  if (view.young === 0) return [];
  return found.limited_by.flatMap((resource) => {
    const item = found.resources.find((row) => row.resource === resource);
    if (!item || item.load === null || item.extra === null || !item.allocatable) return [];
    const total = item.load + item.extra;
    return [
      plural(
        view.young,
        "When the {count} new group matures, {resource} reaches {amount} of {capacity}: {pct} of the capacity.",
        "When the {count} new groups mature, {resource} reaches {amount} of {capacity}: {pct} of the capacity.",
        {
          resource: CAPACITY_RESOURCE_LABELS[resource],
          amount: quantity(item.unit, total),
          capacity: quantity(item.unit, item.allocatable),
          pct: formatPercent((total / item.allocatable) * 100),
        },
      ),
    ];
  });
}

export type GroupLowest =
  | { state: "waiting" }
  | { state: "unknown"; clusters: string[] }
  | { state: "known"; groups: number; namespaces: number; clusters: string[] };

/**
 * Active-active clusters each run every application, so a new group needs room in all of them: the
 * group gets the lowest result, and the clusters that give it are the bottleneck. A cluster without
 * a number leaves the group without one, as a guess could be too high.
 */
export function groupLowest(
  items: { name: string; view: RemainingView | undefined }[],
  kind: CapacityKind,
): GroupLowest {
  if (items.some((item) => item.view === undefined)) return { state: "waiting" };
  const results = items.map((item) => {
    const found = item.view && !item.view.partial ? scenarioOf(item.view, kind) : undefined;
    return {
      name: item.name,
      groups: found?.groups ?? null,
      namespaces: found?.namespaces ?? null,
    };
  });
  const missing = results.filter((item) => item.groups === null || item.namespaces === null);
  if (missing.length) return { state: "unknown", clusters: missing.map((item) => item.name) };
  const groups = Math.min(...results.map((item) => item.groups ?? 0));
  const lowest = results.filter((item) => item.groups === groups);
  return {
    state: "known",
    groups,
    namespaces: Math.min(...lowest.map((item) => item.namespaces ?? 0)),
    clusters: lowest.map((item) => item.name),
  };
}
