import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { Cluster } from "../src/types/api";
import {
  buildOption,
  type Colors,
  type LineSpec,
  selectLines,
  toShares,
  UNITS,
} from "../src/utils/charts";
import { comparisonLines } from "../src/utils/comparison";
import {
  cluster,
  history,
  json,
  mockApi,
  node,
  page,
  renderApp,
  type SentRequest,
  series,
  summary,
} from "./helpers";

// Canvas does not exist in jsdom. What is drawn is tested through the option.
vi.mock("../src/components/Chart", () => ({
  default: ({ label }: { label: string }) => <div role="img" aria-label={label} />,
}));

const usage: LineSpec = { name: "Usage", color: "--series-2", metric: "cluster_cpu_usage" };
const colors = new Proxy({}, { get: (_, token) => `color of ${String(token)}` }) as Colors;

describe("chart mapping", () => {
  const data = history(
    series("cluster_cpu_usage", [10, null, 30, 40]),
    series("cluster_cpu_usage", [1, 1, 3, null], { cluster_id: "c-2" }),
  );

  it("draws the chosen statistic and names what is missing", () => {
    const missing = { ...usage, name: "Limit", metric: "cluster_cpu_limit" };
    const result = selectLines(data, [usage, missing], "maximum");
    expect(result.missing).toEqual(["Limit"]);
    expect(result.lines[0]?.values).toEqual([11, null, 31, 41]);
    expect(result.lines[0]?.statistics).toEqual({
      average: 80 / 3,
      minimum: 9,
      maximum: 41,
      latest: 40,
    });
  });

  it("scales thresholds with the capacity and draws constants", () => {
    const { lines } = selectLines(
      data,
      [
        { ...usage, factor: 0.5 },
        { name: "Warning", color: "--muted", constant: 0.8 },
      ],
      "average",
    );
    expect(lines[0]?.values).toEqual([5, null, 15, 20]);
    expect(lines[1]?.values).toEqual([0.8, 0.8, 0.8, 0.8]);
  });

  it("calculates shares only where every cluster was measured", () => {
    const specs = ["c-1", "c-2"].map((clusterId) => ({ ...usage, clusterId }));
    const shares = toShares(selectLines(data, specs, "average").lines);
    expect(shares.map(({ values }) => values)).toEqual([
      [10 / 11, null, 30 / 33, null],
      [1 / 11, null, 3 / 33, null],
    ]);
  });

  it("keeps gaps open and marks points without neighbours", () => {
    const { lines } = selectLines(data, [usage], "average");
    const option = buildOption(data.timestamps, lines, "cores", colors);
    const [line] = option.series as { connectNulls: boolean; color: string; data: unknown[] }[];
    const at = (hour: number) => Date.UTC(2026, 0, 1, hour);
    expect(line?.connectNulls).toBe(false);
    expect(line?.color).toBe("color of --series-2");
    expect(line?.data).toEqual([
      { value: [at(0), 10], symbol: "circle", symbolSize: 4 },
      [at(3), null],
      [at(6), 30],
      [at(9), 40],
    ]);
  });

  it("draws bytes in GiB and ratios in percent", () => {
    const point = (value: number, unit: "bytes" | "ratio") => {
      const line = { name: "", color: "--ink" as const, dashed: false, statistics: null };
      const option = buildOption(
        ["2026-01-01T00:00:00Z", "2026-01-01T01:00:00Z"],
        [{ ...line, values: [value, value] }],
        unit,
        colors,
      );
      return (option.series as { data: [number, number][] }[])[0]?.data[0]?.[1];
    };
    expect(point(3 * 1024 ** 3, "bytes")).toBe(3);
    expect(point(0.42, "ratio")).toBeCloseTo(42);
    expect(UNITS.ratio.format(0.425)).toBe("42.5%");
  });

  it("puts names into the tooltip as text", () => {
    const { lines } = selectLines(data, [{ ...usage, name: "<img src=x>" }], "average");
    const { tooltip } = buildOption(data.timestamps, lines, "cores", colors) as {
      tooltip: { formatter: (params: { dataIndex: number }[]) => HTMLElement };
    };
    const content = tooltip.formatter([{ dataIndex: 1 }]);
    expect(content.querySelector("img")).toBeNull();
    expect(content).toHaveTextContent("No data <img src=x>");
  });

  it("keeps the color of a cluster when others are removed", () => {
    const all = ["a", "b", "c"].map((id) => ({ cluster_id: id, display_name: id }));
    const [line] = comparisonLines(all.slice(2), all, "cluster_cpu_usage");
    expect(line?.color).toBe("--series-3");
  });
});

const withData = (
  id: string,
  kind: "synthetic" | "real",
  overrides: Partial<Cluster> = {},
): Cluster => ({
  ...cluster,
  cluster_id: id,
  display_name: `Name of ${id}`,
  group: null,
  active_dataset: { uid: `d-${kind}`, kind, name: "Data" },
  ...overrides,
});
const historyRequests = (sent: SentRequest[]) =>
  sent
    .filter(({ path }) => path.startsWith("/metrics/history"))
    .map(({ path }) => new URLSearchParams(path.split("?")[1]));

describe("cluster history", () => {
  const one = withData("c-1", "synthetic");
  const answers = {
    "/clusters": json(page([one, withData("c-2", "synthetic")])),
    "/clusters/c-1": json(one),
    "/clusters/c-2": json(withData("c-2", "synthetic")),
    "/clusters/c-2/nodes": json([]),
    "/clusters/c-1/nodes": json([
      node,
      { ...node, node: "worker-2", status: "removed", values: {} },
      { ...node, node: "infra-0", role: "infra", values: { node_cpu_request: 1, node_cpu_allocatable: 4 } },
    ]),
    "/metrics/history": json(
      history(
        series("cluster_cpu_allocatable", [100, 100, 100, 100]),
        series("cluster_cpu_usage", [10, 20, 30, 40]),
      ),
    ),
  };

  it("shows figures, resolution, source and what was not measured", async () => {
    mockApi(answers);
    renderApp("/clusters/c-1");
    const figures = await screen.findByRole("table", { name: "Figures of CPU" });
    expect(within(figures).getByRole("row", { name: /Usage/ })).toHaveTextContent("Usage2594140");
    expect(within(figures).getByRole("row", { name: /Warning at 80%/ })).toHaveTextContent(
      "8079.280.880",
    );
    expect(await screen.findByRole("img", { name: /^CPU over time/ })).toBeInTheDocument();
    const note = screen.getByText(/Each point is the average of 3 h/);
    expect(note).toHaveTextContent("Not measured: Request.");
    expect(note).toHaveTextContent(/synthetic/i);
    expect(screen.getAllByText("No data in this period")).toHaveLength(4);
  });

  it("asks for the chosen period and offers the same selection as CSV", async () => {
    const sent = mockApi(answers);
    renderApp("/clusters/c-1");
    await userEvent.selectOptions(await screen.findByLabelText("Period"), "Last 7 days");
    await waitFor(() => {
      expect(historyRequests(sent).map((query) => query.get("days"))).toEqual(["30", "7"]);
    });
    const link = screen.getByRole("link", { name: "Export CSV" });
    const exported = new URL(link.getAttribute("href") ?? "", "http://localhost");
    expect(exported.pathname).toBe("/api/v1/metrics/export");
    expect([...exported.searchParams]).toEqual([...(historyRequests(sent).at(-1) ?? [])]);
  });

  it("includes the last day of a date range and refuses a reversed one", async () => {
    const sent = mockApi(answers);
    renderApp("/clusters/c-1?range=custom&from=2026-03-01&to=2026-03-02");
    await screen.findByRole("table", { name: "Figures of CPU" });
    const [query] = historyRequests(sent);
    expect(query?.get("start")).toBe(new Date(2026, 2, 1).toISOString());
    expect(query?.get("end")).toBe(new Date(2026, 2, 3).toISOString());
    expect(query?.has("days")).toBe(false);

    await userEvent.clear(screen.getByLabelText("Last day"));
    await userEvent.type(screen.getByLabelText("Last day"), "2026-02-01");
    expect(await screen.findByText(/Choose a first day/)).toBeInTheDocument();
    expect(screen.queryByRole("table", { name: "Figures of CPU" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Export CSV" })).not.toBeInTheDocument();
  });

  it("switches between averages and peaks without a new request", async () => {
    const sent = mockApi(answers);
    renderApp("/clusters/c-1");
    await screen.findByRole("table", { name: "Figures of CPU" });
    await userEvent.selectOptions(screen.getByLabelText("Long periods show"), "Highest values");
    expect(await screen.findByText(/Each point is the maximum of 3 h/)).toBeInTheDocument();
    expect(historyRequests(sent)).toHaveLength(1);
  });

  it("shows nodes and the history of one of them", async () => {
    const sent = mockApi(answers);
    renderApp("/clusters/c-1");
    const table = await screen.findByRole("table", { name: "Nodes" });
    const row = within(table).getByRole("row", { name: /worker-1/ });
    expect(row).toHaveTextContent("Ready50%8 coresNo data");
    expect(row).toHaveTextContent("worker-1WorkerReady");
    expect(within(table).getByRole("row", { name: /worker-2/ })).toHaveTextContent("Removed");
    // Nodes outside the capacity are shown for the health of the cluster.
    expect(within(table).getByRole("row", { name: /infra-0/ })).toHaveTextContent("InfraReady25%");
    expect(screen.getByText(/count worker nodes only/)).toBeInTheDocument();
    await userEvent.click(within(table).getByRole("button", { name: "Show history of worker-1" }));
    expect(await screen.findByRole("heading", { name: "History of worker-1" })).toBeInTheDocument();
    await waitFor(() => {
      const query = historyRequests(sent).at(-1);
      expect(query?.get("node")).toBe("worker-1");
      expect(query?.getAll("metric").every((metric) => metric.startsWith("node_"))).toBe(true);
    });
  });

  it("switches to another cluster and keeps the period, not the node", async () => {
    const sent = mockApi(answers);
    renderApp("/clusters/c-1?range=90&node=worker-1");
    await userEvent.selectOptions(await screen.findByLabelText("Switch cluster"), "Name of c-2");
    expect(await screen.findByRole("heading", { name: "Name of c-2" })).toBeInTheDocument();
    await waitFor(() => {
      const query = historyRequests(sent).at(-1);
      expect(query?.get("cluster_id")).toBe("c-2");
      expect(query?.get("days")).toBe("90");
      expect(query?.has("node")).toBe(false);
    });
  });

  it("shows a failed request", async () => {
    mockApi({ ...answers, "/metrics/history": json({ detail: "Too many points" }, 422) });
    renderApp("/clusters/c-1");
    expect(await screen.findByText("Too many points")).toBeInTheDocument();
  });
});

describe("cluster comparison", () => {
  const group = { id: 1, name: "pair" };
  const clusters = [
    withData("r-1", "real"),
    withData("s-1", "synthetic", { group }),
    withData("s-2", "synthetic", { group }),
  ];

  it("starts with an active-active group and shows how it shares the load", async () => {
    const sent = mockApi({
      "/clusters": json(page(clusters)),
      "/metrics/history": json(
        history(
          series("cluster_cpu_usage", [30, 30, 30, 30], { cluster_id: "s-1" }),
          series("cluster_cpu_usage", [10, 10, 10, 10], { cluster_id: "s-2" }),
        ),
      ),
    });
    renderApp("/clusters/_compare?metric=cpu-usage");
    const shares = await screen.findByRole("table", {
      name: "Figures of CPU usage, distribution between the clusters",
    });
    expect(within(shares).getByRole("row", { name: /Name of s-1/ })).toHaveTextContent("75%");
    expect(within(shares).getByRole("row", { name: /Name of s-2/ })).toHaveTextContent("25%");
    expect(historyRequests(sent)[0]?.getAll("cluster_id")).toEqual(["s-1", "s-2"]);
  });

  it("never combines real and synthetic clusters", async () => {
    const sent = mockApi({ "/clusters": json(page(clusters)) });
    renderApp("/clusters/_compare?clusters=r-1,s-1");
    expect(await screen.findByRole("checkbox", { name: "Name of r-1" })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: /Name of s-1/ })).toBeDisabled();
    expect(historyRequests(sent)[0]?.getAll("cluster_id")).toEqual(["r-1"]);

    await userEvent.click(screen.getByRole("checkbox", { name: "Name of r-1" }));
    expect(await screen.findByText("No cluster chosen")).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: /Name of s-1/ })).toBeEnabled();
  });
});

describe("overview history", () => {
  it("asks for real and synthetic clusters separately and marks stale data", async () => {
    const sent = mockApi({
      "/metrics/summary": json([
        summary,
        {
          ...summary,
          cluster_id: "r-1",
          display_name: "Real One",
          dataset: { uid: "d-2", kind: "real", name: "Collected" },
          stale: true,
        },
      ]),
    });
    renderApp("/");
    expect(await screen.findByText("Stale")).toBeInTheDocument();
    await waitFor(() => {
      expect(historyRequests(sent).map((query) => query.getAll("cluster_id"))).toEqual([
        ["r-1"],
        ["c-1"],
      ]);
    });
  });
});
