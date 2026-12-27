import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { CapacityKind, CapacityScenario, RemainingView } from "../src/types/api";
import {
  cellText,
  EMPTY_INPUTS,
  explanation,
  groupLowest,
  parseRemaining,
  reasons,
  REMAINING_DEFAULTS,
} from "../src/utils/remaining";
import { cluster, json, mockApi, page, renderApp, summary } from "./helpers";

const GIB = 1024 ** 3;

function scenario(
  kind: CapacityKind,
  groups: number | null,
  values: { cpu: number; memory: number },
): CapacityScenario {
  const row = (resource: "cpu" | "memory" | "pods", average: number, fits: number) => ({
    resource,
    unit:
      resource === "cpu"
        ? ("cores" as const)
        : resource === "memory"
          ? ("bytes" as const)
          : ("count" as const),
    allocatable: null,
    budget: null,
    load: null,
    average,
    extra: null,
    remaining: null,
    fits,
    problem: null,
  });
  return {
    kind,
    groups,
    namespaces: groups === null ? null : Math.floor(groups * 3.5 + 0.5),
    limited_by: groups === null ? [] : ["cpu"],
    resources: [row("cpu", values.cpu, 12), row("memory", values.memory, 14), row("pods", 20, 27)],
    problems: groups === null ? ["undefined_limits:cpu"] : [],
  };
}

// The acceptance example: 12 groups (≈42 NS), limited by CPU.
const view: RemainingView = {
  cluster_id: "c-1",
  dataset: { uid: "d-1", kind: "synthetic", name: "First" },
  partial: false,
  calculated_at: "2026-12-27T12:00:00Z",
  data_hour: "2026-12-27T11:00:00Z",
  maturity_days: 30,
  window_days: 30,
  safety_pct: 20,
  period_start: "2026-11-27T12:00:00Z",
  period_end: "2026-12-27T12:00:00Z",
  used_days: 30,
  mature: 8,
  young: 3,
  unknown: 1,
  namespaces_per_group: 3.5,
  young_groups: [{ name: "new-a", opened: "2026-12-20T00:00:00Z", age_days: 7.5, namespaces: 2 }],
  unknown_groups: ["legacy"],
  without_limits: 1,
  profile: [],
  scenarios: [
    scenario("request", 12, { cpu: 4, memory: 8 * GIB }),
    scenario("usage", 30, { cpu: 1.5, memory: 3 * GIB }),
    scenario("limit", null, { cpu: 8, memory: 16 * GIB }),
  ],
  problems: [],
};

describe("remaining NS capacity settings", () => {
  it("takes the defaults for empty fields and keeps 0 %", () => {
    expect(parseRemaining(EMPTY_INPUTS).values).toEqual(REMAINING_DEFAULTS);
    expect(parseRemaining({ ...EMPTY_INPUTS, safety: "0" }).values?.safety_pct).toBe(0);
    expect(parseRemaining({ ...EMPTY_INPUTS, safety: "12,5" }).values?.safety_pct).toBe(12.5);
  });

  it("refuses values outside their range, each field alone", () => {
    for (const safety of ["100", "-1", "abc"]) {
      const found = parseRemaining({ ...EMPTY_INPUTS, safety });
      expect(found.values).toBeNull();
      expect(found.errors.safety).toBeDefined();
    }
    const days = parseRemaining({ maturity: "0", window: "366", safety: "" });
    expect(days.errors.maturity).toBeDefined();
    expect(days.errors.window).toBeDefined();
    expect(days.errors.safety).toBeUndefined();
    expect(
      parseRemaining({ maturity: "2.5", window: "", safety: "" }).errors.maturity,
    ).toBeDefined();
  });

  it("keeps one duration when the other changes", () => {
    expect(parseRemaining({ maturity: "60", window: "", safety: "" }).values).toEqual({
      ...REMAINING_DEFAULTS,
      maturity_days: 60,
    });
    expect(parseRemaining({ maturity: "", window: "7", safety: "" }).values).toEqual({
      ...REMAINING_DEFAULTS,
      window_days: 7,
    });
  });
});

describe("remaining NS capacity text", () => {
  it("shows the result of the chosen calculation, or insufficient data", () => {
    expect(cellText(view, "request")).toBe("12 groups (≈42 NS)");
    expect(cellText(view, "usage")).toBe("30 groups (≈105 NS)");
    expect(cellText(view, "limit")).toBe("Insufficient data");
    expect(cellText({ ...view, partial: true }, "request")).toBe(
      "Not for a role limited to namespaces",
    );
  });

  it("says that groups have no creation date rather than that they are young", () => {
    const undated: RemainingView = {
      ...view,
      mature: 0,
      young: 0,
      unknown: 4,
      scenarios: [
        {
          ...scenario("request", null, { cpu: 4, memory: 8 * GIB }),
          problems: ["no_mature_groups", "no_reference:cpu"],
        },
      ],
    };
    expect(reasons(undated, "request")).toEqual(["No group has a creation date yet."]);
  });

  it("explains the request calculation with its own numbers", () => {
    expect(explanation(view, "request")).toEqual([
      "In the Request calculation each new group is assumed to request 4 CPU cores and 8 GiB of memory on average, with 20 pods and 3.5 namespaces.",
      "Only groups at least 30 days old are in the average of the last 30 days.",
      "After the expected extra need of the new groups and a 20% safety margin, there is room for about 12 groups (42 namespaces).",
      "CPU limits the capacity.",
    ]);
    expect(explanation(view, "limit")).toBeNull();
  });

  it("says where the limiting resource stands once the new groups mature", () => {
    const request = scenario("request", 12, { cpu: 4, memory: 8 * GIB });
    const pods = {
      ...request,
      limited_by: ["pods" as const],
      resources: request.resources.map((row) =>
        row.resource === "pods" ? { ...row, allocatable: 2000, load: 1000, extra: 60 } : row,
      ),
    };
    const found = explanation({ ...view, scenarios: [pods] }, "request");
    expect(found?.at(-1)).toBe(
      "When the 3 new groups mature, Pods reaches 1,060 of 2,000: 53% of the capacity.",
    );
    expect(explanation({ ...view, young: 0, scenarios: [pods] }, "request")).toHaveLength(4);
  });
});

describe("remaining NS capacity column", () => {
  function setUp() {
    return mockApi({
      "/clusters": json(page([cluster])),
      "/metrics/summary": json([summary]),
      "/growth/clusters/c-1/remaining": json(view),
    });
  }

  it("shows the request result, switches the calculation and explains the row", async () => {
    setUp();
    renderApp("/clusters");
    const table = await screen.findByRole("table", { name: "Group pair" });
    expect(
      within(table).getByRole("columnheader", { name: /Remaining NS capacity/ }),
    ).toBeVisible();
    expect(await within(table).findByRole("button", { name: "12 groups (≈42 NS)" })).toBeVisible();
    expect(screen.getByText("Cluster One, Request calculation")).toBeVisible();
    expect(screen.getByText(/there is room for about 12 groups \(42 namespaces\)/)).toBeVisible();

    await userEvent.selectOptions(
      screen.getByRole("combobox", { name: "Calculation for remaining NS capacity" }),
      "usage",
    );
    expect(within(table).getByRole("button", { name: "30 groups (≈105 NS)" })).toBeVisible();
    expect(screen.getByText("Cluster One, Usage calculation")).toBeVisible();

    await userEvent.selectOptions(
      screen.getByRole("combobox", { name: "Calculation for remaining NS capacity" }),
      "limit",
    );
    expect(within(table).getByRole("button", { name: "Insufficient data" })).toBeVisible();
    expect(screen.getAllByText(/a new group has containers without limits/)[0]).toBeVisible();
  });

  it("sends the settings, keeps 0 % and sends nothing while a field is wrong", async () => {
    const sent = setUp();
    renderApp("/clusters");
    await screen.findByRole("button", { name: "12 groups (≈42 NS)" });
    const requests = () =>
      sent.filter(({ path }) => path.includes("/remaining")).map(({ path }) => path);
    expect(requests()[0]).toBe(
      "/growth/clusters/c-1/remaining?maturity_days=30&window_days=30&safety_pct=20",
    );

    // The fields start with the defaults written in.
    expect(screen.getByLabelText("Group maturity (days)")).toHaveValue("30");
    expect(screen.getByLabelText("Safety margin (%)")).toHaveValue("20");
    expect(screen.getAllByText("Default: 30")[0]).toBeVisible();

    await userEvent.clear(screen.getByLabelText("Safety margin (%)"));
    await userEvent.type(screen.getByLabelText("Safety margin (%)"), "100");
    expect(
      screen.getByText("Enter a percentage from 0 up to, but not including, 100."),
    ).toBeVisible();
    await userEvent.clear(screen.getByLabelText("Safety margin (%)"));
    await userEvent.type(screen.getByLabelText("Safety margin (%)"), "0");
    await userEvent.clear(screen.getByLabelText("Group maturity (days)"));
    await userEvent.type(screen.getByLabelText("Group maturity (days)"), "45");
    await waitFor(() => {
      expect(requests()).toContain(
        "/growth/clusters/c-1/remaining?maturity_days=45&window_days=30&safety_pct=0",
      );
    });
    expect(requests().some((path) => path.includes("safety_pct=100"))).toBe(false);
  });
});

describe("remaining NS capacity of an active-active group", () => {
  const withRequest = (groups: number | null, namespaces?: number): RemainingView => ({
    ...view,
    scenarios: [
      {
        ...scenario("request", groups, { cpu: 4, memory: 8 * GIB }),
        namespaces: groups === null ? null : (namespaces ?? groups * 4),
      },
    ],
  });

  it("takes the lowest cluster and names every cluster that gives it", () => {
    expect(
      groupLowest(
        [
          { name: "A", view: withRequest(4, 16) },
          { name: "B", view: withRequest(30, 119) },
        ],
        "request",
      ),
    ).toEqual({ state: "known", groups: 4, namespaces: 16, clusters: ["A"] });
    expect(
      groupLowest(
        [
          { name: "A", view: withRequest(4, 16) },
          { name: "B", view: withRequest(4, 15) },
        ],
        "request",
      ),
    ).toEqual({ state: "known", groups: 4, namespaces: 15, clusters: ["A", "B"] });
  });

  it("gives no number while a cluster has none or is still calculating", () => {
    expect(
      groupLowest(
        [
          { name: "A", view: withRequest(4) },
          { name: "B", view: withRequest(null) },
        ],
        "request",
      ),
    ).toEqual({ state: "unknown", clusters: ["B"] });
    expect(
      groupLowest(
        [
          { name: "A", view: withRequest(4) },
          { name: "B", view: undefined },
        ],
        "request",
      ),
    ).toEqual({ state: "waiting" });
  });

  it("shows the whole group under its clusters", async () => {
    const second = { ...summary, cluster_id: "c-2", display_name: "Cluster Two" };
    mockApi({
      "/clusters": json(
        page([cluster, { ...cluster, id: 2, cluster_id: "c-2", display_name: "Cluster Two" }]),
      ),
      "/metrics/summary": json([summary, second]),
      "/growth/clusters/c-1/remaining": json(withRequest(4, 16)),
      "/growth/clusters/c-2/remaining": json(withRequest(30, 119)),
    });
    renderApp("/clusters");
    const table = await screen.findByRole("table", { name: "Group pair" });
    const row = (await within(table).findByRole("rowheader", { name: "Whole group" })).closest(
      "tr",
    );
    expect(row).not.toBeNull();
    expect(await within(row as HTMLElement).findByText("4 groups (≈16 NS)")).toBeVisible();
    expect(within(row as HTMLElement).getByText("Bottleneck: Cluster One")).toBeVisible();
  });
});
