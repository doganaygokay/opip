import type { BusinessEvent, EventInput, EventKind, EventSuggestion } from "../types/api";
import type { EventMarker } from "./charts";
import { formatGrowth, metricLabel } from "./forecast";
import { formatTime } from "./format";
import { parseNumber } from "./forms";
import { plural, t } from "../i18n";

export const EVENT_KINDS: Record<EventKind, { label: string; description: string }> = {
  step: {
    label: t("Permanent change"),
    description: t("Demand moves to another level and stays there, such as a migration."),
  },
  pulse: {
    label: t("Temporary change"),
    description: t("Demand changes and returns, such as a load test."),
  },
  ramp: {
    label: t("Change of growth"),
    description: t("From the start on, demand grows faster or slower every day."),
  },
  seasonal: {
    label: t("Recurring change"),
    description: t("A temporary change that comes back after a fixed number of days."),
  },
  capacity: {
    label: t("Change of capacity"),
    description: t("Worker nodes are added or removed. Demand stays the same."),
  },
};

export const WORKERS = "cluster_workers_total";
const GIB = 1024 ** 3;

/** Inputs for the expected change. People think of memory in GiB, the API takes bytes. */
export const IMPACTS = [
  { metric: "cluster_cpu_request", label: t("CPU request (cores)"), factor: 1 },
  { metric: "cluster_memory_request", label: t("Memory request (GiB)"), factor: GIB },
  { metric: "cluster_pods_running", label: t("Running pods"), factor: 1 },
  { metric: "cluster_cpu_usage", label: t("CPU usage (cores)"), factor: 1 },
  { metric: "cluster_memory_working_set", label: t("Memory working set (GiB)"), factor: GIB },
] as const;

export interface EventFormValues {
  name: string;
  description: string;
  kind: EventKind;
  /** In the format of a datetime-local input, in the time zone of the browser. */
  starts: string;
  ends: string;
  repeat: string;
  impacts: Partial<Record<string, string>>;
  nodes: string;
  hypothetical: boolean;
}

export const NEW_EVENT: EventFormValues = {
  name: "",
  description: "",
  kind: "step",
  starts: "",
  ends: "",
  repeat: "",
  impacts: {},
  nodes: "",
  hypothetical: false,
};

/** An ISO time as a datetime-local input shows it. */
export function toLocalInput(iso: string | null): string {
  if (!iso) return "";
  const time = new Date(iso);
  return new Date(time.getTime() - time.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
}

export function eventToForm(event: BusinessEvent): EventFormValues {
  const { impacts } = event;
  return {
    name: event.name,
    description: event.description ?? "",
    kind: event.kind,
    starts: toLocalInput(event.starts_at),
    ends: toLocalInput(event.ends_at),
    repeat: event.repeat_days ? String(event.repeat_days) : "",
    impacts: Object.fromEntries(
      IMPACTS.filter(({ metric }) => impacts[metric] !== undefined).map(({ metric, factor }) => [
        metric,
        String(Number(((impacts[metric] ?? 0) / factor).toPrecision(8))),
      ]),
    ),
    nodes: impacts[WORKERS] === undefined ? "" : String(impacts[WORKERS]),
    hypothetical: event.hypothetical,
  };
}

/** A suggestion says when something happened. Its size is estimated with every forecast. */
export const suggestionToForm = (suggestion: EventSuggestion): EventFormValues => ({
  ...NEW_EVENT,
  kind: suggestion.kind,
  starts: toLocalInput(suggestion.starts_at),
  ends: toLocalInput(suggestion.ends_at),
});

export type EventErrors = Partial<Record<string, string>>;

export const needsEnd = (kind: EventKind) => kind === "pulse" || kind === "seasonal";

/** Checks the form and translates it for the API. */
export function formToEvent(
  clusterId: string,
  form: EventFormValues,
): { errors: EventErrors; body: EventInput } {
  const errors: EventErrors = {};
  const { kind } = form;
  const hasEnd = kind !== "step";
  if (!form.name.trim()) errors.name = t("Enter a name");
  if (!form.starts) errors.starts = t("Enter when it starts");
  if (needsEnd(kind) && !form.ends) errors.ends = t("Enter when it ends");
  else if (hasEnd && form.ends && form.ends <= form.starts) {
    errors.ends = t("The end must be after the start");
  }
  const repeat = Number(form.repeat);
  if (kind === "seasonal" && !(Number.isInteger(repeat) && repeat >= 1 && repeat <= 366)) {
    errors.repeat = t("Enter whole days from 1 to 366");
  }
  const impacts: Record<string, number> = {};
  if (kind === "capacity") {
    const nodes = Number(form.nodes);
    if (!form.nodes.trim() || !Number.isInteger(nodes) || nodes === 0) {
      errors.nodes = t("Enter a whole number, negative for removed nodes");
    }
    impacts[WORKERS] = nodes;
  } else {
    for (const { metric, factor } of IMPACTS) {
      const text = form.impacts[metric]?.trim();
      if (!text) continue;
      const value = parseNumber(text);
      if (Number.isFinite(value)) impacts[metric] = value * factor;
      else errors[metric] = t("Enter a number");
    }
  }
  const iso = (local: string) => (local ? new Date(local).toISOString() : "");
  return {
    errors,
    body: {
      cluster_id: clusterId,
      name: form.name.trim(),
      description: form.description.trim() || null,
      kind,
      starts_at: iso(form.starts),
      ends_at: hasEnd && form.ends ? iso(form.ends) : null,
      repeat_days: kind === "seasonal" ? repeat : null,
      impacts,
      hypothetical: form.hypothetical,
    },
  };
}

const UNIT_OF = (metric: string) =>
  metric.includes("_cpu_") ? "cores" : metric.includes("_memory_") ? "bytes" : "count";

export function impactText(
  impacts: Partial<Record<string, number>>,
  kind: EventKind,
  unknown: string,
): string {
  const nodes = impacts[WORKERS];
  if (nodes !== undefined) {
    const sign = nodes > 0 ? "+" : "−";
    return sign + plural(Math.abs(nodes), "{count} worker node", "{count} worker nodes");
  }
  const parts = Object.entries(impacts).map(([metric, value]) => {
    const growth = formatGrowth(value ?? 0, UNIT_OF(metric));
    const text = kind === "ramp" ? t("{growth} a day", { growth }) : growth;
    return `${metricLabel(metric)} ${text}`;
  });
  return parts.length > 0 ? parts.join(", ") : unknown;
}

export function periodText(
  event: Pick<BusinessEvent, "starts_at" | "ends_at"> & { repeat_days?: number | null },
): string {
  const start = formatTime(event.starts_at);
  if (!event.ends_at) return t("From {start}", { start });
  const period = t("{start} to {end}", { start, end: formatTime(event.ends_at) });
  if (!event.repeat_days) return period;
  return `${period}, ${plural(event.repeat_days, "again every day", "again every {count} days")}`;
}

/** Events that fall into the shown period, in the order of their numbers. */
export const markersWithin = <T extends EventMarker>(events: T[], start: string, end: string) =>
  events.filter(
    ({ starts_at }) =>
      new Date(starts_at) >= new Date(start) && new Date(starts_at) < new Date(end),
  );
