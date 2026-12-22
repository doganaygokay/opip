import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type {
  ForecastChart,
  GroupView,
  LimitCrossing,
  LimitStatus,
  MetricHistory,
  Pool,
  PoolForecast,
  ScenarioResult,
} from "../src/types/api";
import {
  crossingText,
  parseAssigned,
  requestText,
  scenarioChart,
  typicalGroup,
} from "../src/utils/growth";
import { formatDate } from "../src/utils/format";
import { cluster, json, me, mockApi, page, renderApp } from "./helpers";

vi.mock("../src/components/Chart", () => ({
  default: ({ label }: { label: string }) => <div role="img" aria-label={label} />,
}));

const ORIGIN = "2026-12-20T00:00:00Z";
const stats = (mean: number) => ({
  mean,
  median: mean,
  p90: mean,
  p95: mean * 1.2,
  maximum: mean * 1.5,
  samples: 168,
  coverage: 1,
});

const view: GroupView = {
  cluster_id: "c-1",
  display_name: "Cluster One",
  dataset: { uid: "d-1", kind: "real", name: "real" },
  partial: false,
  period_start: "2026-12-13T00:00:00Z",
  period_end: ORIGIN,
  bucket_seconds: 3600,
  environment: null,
  groups: [
    {
      name: "payment-api",
      environments: [
        {
          environment: "dev",
          namespace: "payment-api-dev",
          source: "suffix",
          first_observed: "2026-12-13T00:00:00Z",
          last_observed: ORIGIN,
        },
        {
          environment: "test",
          namespace: "pay-test",
          source: "manual",
          first_observed: "2026-12-16T00:00:00Z",
          last_observed: ORIGIN,
        },
      ],
      first_observed: "2026-12-13T00:00:00Z",
      consumption: { cpu_request: stats(1.4), pods: stats(5) },
    },
  ],
  typical: {
    cpu_request: {
      mean: 1.4,
      median: 1.4,
      groups: 1,
      measured_empty: 0,
      without_data: 0,
    },
    memory_request: {
      mean: 2 * 1024 ** 3,
      median: 2 * 1024 ** 3,
      groups: 1,
      measured_empty: 0,
      without_data: 0,
    },
    pods: { mean: 5, median: 5, groups: 1, measured_empty: 0, without_data: 0 },
  },
  environments_per_group: 2,
  unmatched: ["tools"],
  system: [],
  conflicts: [],
  observed_since: "2026-12-13T00:00:00Z",
  openings_counted_from: "2026-12-14T00:00:00Z",
  openings: [
    {
      group: "payment-api",
      environment: "test",
      kind: "expanded",
      at: "2026-12-16T00:00:00Z",
    },
  ],
  business: { clusters: ["c-1", "c-2"], groups: 1 },
  pending_before: null,
};

const crossing = (
  pct: number,
  day: number | null,
  status: LimitStatus = "reached",
): LimitCrossing => ({
  pct,
  status,
  day,
  at: day === null ? null : new Date(Date.parse(ORIGIN) + day * 86_400_000).toISOString(),
});

const result: ScenarioResult = {
  cluster_id: "c-1",
  dataset: { uid: "d-1", kind: "real", name: "real" },
  origin: ORIGIN,
  stale: false,
  horizon_days: 3,
  lead_days: 15,
  threshold_pct: 80,
  reserve_pct: 0,
  days_per_month: 30.4375,
  resources: [
    {
      resource: "cpu_request",
      unit: "cores",
      kind: "request",
      present: 320,
      capacity: 500,
      per_group: 4,
      cases: [
        {
          name: "base",
          change_per_day: 2,
          path: [320, 322, 324, 326],
          crossings: [
            crossing(70, 0, "exceeded"),
            crossing(80, 40),
            crossing(90, 65),
            crossing(100, 90),
          ],
          planning: {
            limit: 400,
            status: "reached",
            day: 40,
            at: "2027-01-29T00:00:00Z",
            request_by_day: 25,
            request_by: "2027-01-14T00:00:00Z",
            overdue: false,
          },
          horizons: [{ days: 7, demand: 334, share: 0.668 }],
        },
      ],
    },
  ],
  first_bottleneck: { base: "cpu_request" },
  fit: {
    by_resource: { cpu_request: 20 },
    groups: 20,
    limited_by: "cpu_request",
    conditional: true,
  },
};

describe("growth calculations shown", () => {
  it("explains every kind of threshold result", () => {
    expect(crossingText(crossing(80, 40), 365)).toBe(
      `${formatDate("2027-01-29T00:00:00Z")}, in 40 days`,
    );
    expect(crossingText(crossing(70, 0, "exceeded"), 365)).toBe("Already reached");
    expect(crossingText({ status: "beyond_horizon", day: null, at: null }, 30)).toBe(
      "Not within 30 days",
    );
    expect(crossingText({ status: "not_growing", day: null, at: null }, 30)).toBe(
      "Not growing: no date",
    );
    expect(crossingText({ status: "no_capacity", day: null, at: null }, 30)).toBe(
      "No capacity to fill",
    );
    expect(crossingText({ status: "no_data", day: null, at: null }, 30)).toBe("No rate known yet");
  });

  it("says when a request is late", () => {
    const planning = result.resources[0]?.cases[0]?.planning;
    if (!planning) throw new Error("fixture");
    expect(requestText(planning)).toBe(`Request by ${formatDate("2027-01-14T00:00:00Z")}`);
    expect(requestText({ ...planning, overdue: true, request_by_day: -3 })).toMatch(
      /^Request overdue since/,
    );
    expect(requestText({ ...planning, request_by: null })).toBe(
      "No request needed within the horizon",
    );
  });

  it("draws measured days, the stored forecast and the scenario on one daily axis", () => {
    const measured: MetricHistory = {
      level: "cluster",
      start: "2026-12-18T00:00:00Z",
      end: ORIGIN,
      interval_seconds: 3600,
      bucket_seconds: 43200,
      timestamps: ["2026-12-18T00:00:00Z", "2026-12-18T12:00:00Z", "2026-12-19T00:00:00Z"],
      series: [
        {
          cluster_id: "c-1",
          display_name: "Cluster One",
          kind: "real",
          metric: "cluster_cpu_request",
          node: null,
          unit: "cores",
          average: [316, 318, null],
          minimum: [316, 318, null],
          maximum: [316, 318, null],
          statistics: { average: 317, minimum: 316, maximum: 318, latest: 318 },
        },
      ],
    };
    const stored = {
      timestamps: ["2026-12-21T00:00:00Z"],
      forecast: [321],
    } as unknown as ForecastChart;
    const chart = scenarioChart(result, "cpu_request", measured, stored);
    expect(chart?.timestamps).toEqual([
      "2026-12-18T00:00:00Z",
      "2026-12-20T00:00:00Z",
      "2026-12-21T00:00:00Z",
      "2026-12-22T00:00:00Z",
      "2026-12-23T00:00:00Z",
    ]);
    const lines = Object.fromEntries(chart?.lines.map((line) => [line.name, line]) ?? []);
    // The two measurements of one day are averaged; a day without one stays empty.
    expect(lines.Measured?.values).toEqual([317, null, null, null, null]);
    expect(lines["Stored forecast"]?.values).toEqual([null, null, 321, null, null]);
    expect(lines["Scenario: Base"]?.values).toEqual([null, 320, 322, 324, 326]);
    expect(lines["Scenario: Base"]?.dashed).toBe(true);
    expect(lines["Planning limit"]?.values).toEqual([400, 400, 400, 400, 400]);
    expect(scenarioChart(result, "pods")).toBeNull();
  });

  it("starts a scenario from the typical group and reads assigned addresses", () => {
    expect(typicalGroup(view)).toMatchObject({
      cpu_request: 1.4,
      pods: 5,
      cpu_usage: null,
    });
    expect(parseAssigned("192.0.2.10 worker-1\n\n192.0.2.11,worker-2\n192.0.2.12")).toEqual({
      "192.0.2.10": "worker-1",
      "192.0.2.11": "worker-2",
      "192.0.2.12": "",
    });
  });
});

const withData = {
  ...cluster,
  active_dataset: { uid: "d-1", kind: "real" as const, name: "real" },
};

describe("application growth page", () => {
  it("shows groups, what is outside them and a scenario next to the forecast", async () => {
    const sent = mockApi({
      "/clusters": json(page([withData])),
      "/growth/clusters/c-1/groups": json(view),
      "/growth/clusters/c-1/mappings": json([]),
      "POST /growth/clusters/c-1/scenario": json(result),
      "/forecasts": json(page([])),
    });
    renderApp("/growth");
    const table = await screen.findByRole("table", {
      name: "Application groups",
    });
    expect(within(table).getByText("payment-api")).toBeInTheDocument();
    expect(within(table).getByText("by hand")).toBeInTheDocument();
    expect(screen.getByText("1 in c-1, c-2")).toBeInTheDocument();
    expect(screen.getByText("tools")).toBeInTheDocument();
    expect(screen.queryByText(/Partial view/)).not.toBeInTheDocument();

    expect(screen.getByLabelText("CPU request (cores)")).toHaveValue("1.4");
    expect(screen.getByLabelText("Memory request (GiB)")).toHaveValue("2");
    await userEvent.click(screen.getByRole("button", { name: "Calculate the scenario" }));
    const body = sent.find((item) => item.method === "POST")?.body as {
      per_group: Record<string, number | null>;
      cases: { name: string; new_groups_per_month: number }[];
      environments_per_group: number;
    };
    expect(body.per_group.cpu_request).toBe(1.4);
    expect(body.per_group.memory_request).toBe(2 * 1024 ** 3);
    expect(body.cases.map((item) => item.name)).toEqual(["low", "base", "high"]);
    expect(body.environments_per_group).toBe(2);
    const thresholds = await screen.findByRole("table", {
      name: "Thresholds of CPU request",
    });
    expect(
      within(thresholds).getByText(`Request by ${formatDate("2027-01-14T00:00:00Z")}`),
    ).toBeInTheDocument();
    expect(screen.getByText("20 (conditional)")).toBeInTheDocument();
  });

  it("labels a partial view, older hours still summarised, and hides what the role may not change", async () => {
    mockApi({
      "/clusters": json(page([withData])),
      "/growth/clusters/c-1/groups": json({
        ...view,
        partial: true,
        pending_before: "2026-06-02T00:00:00Z",
      }),
      "/auth/me": json(me(["growth.view"])),
    });
    renderApp("/growth", { signedIn: me(["growth.view"]) });
    expect(await screen.findByText(/Partial view/)).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent(/still summarising older measurements/);
    expect(screen.queryByRole("button", { name: "Put into the group" })).not.toBeInTheDocument();
    expect(screen.queryByText("Growth scenario")).not.toBeInTheDocument();
  });
});

const pool: Pool = {
  id: 1,
  name: "egress-a",
  network_zone: "zone-1",
  description: null,
  enabled: true,
  clusters: ["c-1"],
  synthetic: false,
  planning_pct: 90,
  reserve_pct: 0,
  lead_days: 14,
  alarm_pcts: [80, 90, 100],
  manual_rate_per_day: null,
  versions: [
    {
      id: 1,
      valid_from: "2026-10-01T00:00:00Z",
      family: 4,
      cidrs: ["192.0.2.0/24"],
      ranges: ["192.0.2.10-192.0.2.109"],
      excluded: [],
      reserved: ["192.0.2.10-192.0.2.19"],
      other_systems: [],
      created_by: "local",
      capacity: "90",
    },
  ],
  snapshots: 2,
  updated_at: ORIGIN,
};

const forecast: PoolForecast = {
  pool,
  origin: ORIGIN,
  age_days: 2,
  occupancy: {
    capacity: "90",
    occupied: 70,
    free: "20",
    requested: 70,
    assigned: 69,
    requested_not_assigned: 1,
    status_only: 0,
    outside: ["198.51.100.7"],
  },
  flow: { given: 18, returned: 6, days: 30, pairs: 1, net_per_day: 0.4 },
  capacity_changes: [],
  cases: [
    {
      name: "direct",
      net_per_day: 0.4,
      source: "snapshots",
      crossings: [crossing(80, 5), crossing(90, 28), crossing(100, 50)],
      planning: {
        limit: 81,
        status: "reached",
        day: 28,
        at: "2027-01-17T00:00:00Z",
        request_by_day: 14,
        request_by: "2027-01-03T00:00:00Z",
        overdue: false,
      },
    },
  ],
  clusters_without_snapshot: [],
};

describe("EgressIP pools page", () => {
  it("shows when a pool runs out and what the numbers mean", async () => {
    mockApi({
      "/network/pools": json([pool]),
      "/network/pools/1/forecast": json(forecast),
      "/network/pools/1/snapshots": json([]),
      "/clusters": json(page([withData])),
    });
    renderApp("/settings/network");
    expect(await screen.findByText("Free as OPIP sees it")).toBeInTheDocument();
    expect(screen.getByText("198.51.100.7")).toBeInTheDocument();
    expect(screen.getByText("18 given, 6 returned in 30 days")).toBeInTheDocument();
    const table = screen.getByRole("table", { name: "Thresholds of egress-a" });
    expect(within(table).getByText("Snapshots")).toBeInTheDocument();
    expect(
      within(table).getByText(`Request by ${formatDate("2027-01-03T00:00:00Z")}`),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "New pool" })).toBeInTheDocument();
  });

  it("saves a pool from what was typed", async () => {
    const sent = mockApi({
      "/network/pools": json([]),
      "/clusters": json(page([withData])),
      "POST /network/pools": json(pool, 201),
    });
    renderApp("/settings/network");
    await userEvent.click(await screen.findByRole("button", { name: "New pool" }));
    await userEvent.type(screen.getByLabelText("Name"), "egress-a");
    await userEvent.click(await screen.findByLabelText("Cluster One (c-1)"));
    await userEvent.type(screen.getByLabelText("Egress networks (CIDR)"), "192.0.2.0/24");
    await userEvent.type(
      screen.getByLabelText("Included ranges"),
      "192.0.2.10-192.0.2.69{enter}192.0.2.60-192.0.2.109",
    );
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    const body = sent.find((item) => item.method === "POST")?.body as {
      clusters: string[];
      addresses: { ranges: string[]; cidrs: string[] };
    };
    expect(body.clusters).toEqual(["c-1"]);
    expect(body.addresses.ranges).toEqual(["192.0.2.10-192.0.2.69", "192.0.2.60-192.0.2.109"]);
    expect(body.addresses.cidrs).toEqual(["192.0.2.0/24"]);
  });
});
