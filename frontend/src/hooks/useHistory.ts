import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useSearchParams } from "react-router";
import { api } from "../services/api";
import type { HistorySelection } from "../types/api";
import type { Statistic } from "../utils/charts";

const REFRESH_MS = 60_000;
const DAYS = ["1", "7", "30", "90", "365"];
const DEFAULT_RANGE = "30";
const DATE = /^\d{4}-\d{2}-\d{2}$/;

export type Period = Pick<HistorySelection, "days" | "start" | "end">;

/** Midnight in the time zone of the browser, as every time in the interface. */
function midnight(date: string, addDays = 0): string | undefined {
  const [year = 0, month = 0, day = 0] = date.split("-").map(Number);
  const result = new Date(year, month - 1, day + addDays);
  return DATE.test(date) && !Number.isNaN(result.getTime()) ? result.toISOString() : undefined;
}

/**
 * The chart filters. They live in the address, so a view can be bookmarked and reloaded.
 * `period` is null while the chosen dates make no sense.
 */
export function useChartFilters() {
  const [search, setSearch] = useSearchParams();
  const range = search.get("range") ?? DEFAULT_RANGE;
  const from = search.get("from") ?? "";
  const to = search.get("to") ?? "";
  const show = search.get("show");
  const statistic: Statistic = show === "maximum" || show === "minimum" ? show : "average";

  let period: Period | null;
  if (range === "custom") {
    const start = midnight(from);
    const end = midnight(to, 1); // the last day is included
    const valid = start !== undefined && end !== undefined && start < end;
    period = valid ? { start, end } : null;
  } else if (range === "all") {
    period = {};
  } else {
    period = { days: Number(DAYS.includes(range) ? range : DEFAULT_RANGE) };
  }

  const change = (values: Record<string, string>) => {
    setSearch(
      (previous) => {
        const next = new URLSearchParams(previous);
        for (const [name, value] of Object.entries(values)) {
          if (value) next.set(name, value);
          else next.delete(name);
        }
        return next;
      },
      { replace: true },
    );
  };
  return { range, from, to, period, statistic, search, change };
}

/** Null while there is nothing to ask for. The previous charts stay visible while loading. */
export function useHistory(selection: HistorySelection | null) {
  return useQuery({
    queryKey: ["history", selection],
    queryFn: ({ signal }) => api.history(selection as HistorySelection, signal),
    enabled: selection !== null,
    placeholderData: keepPreviousData,
    refetchInterval: REFRESH_MS,
  });
}

export function useNodes(clusterId: string) {
  return useQuery({
    queryKey: ["nodes", clusterId],
    queryFn: ({ signal }) => api.nodes(clusterId, signal),
    refetchInterval: REFRESH_MS,
  });
}
