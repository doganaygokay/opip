import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type {
  BusinessEvent,
  Cluster,
  Crossing,
  Forecast,
  ForecastChart,
  ForecastSeries,
} from "../src/types/api";
import { buildOption, type Colors } from "../src/utils/charts";
import {
  defaultThreshold,
  forecastLines,
  formatGrowth,
  headline,
  nodesSentence,
} from "../src/utils/forecast";
import { cluster, job, json, mockApi, page, renderApp } from "./helpers";

// Canvas does not exist in jsdom. What is drawn is tested through the option.
vi.mock("../src/components/Chart", () => ({
  default: ({ label }: { label: string }) => <div role="img" aria-label={label} />,
}));

const crossing = (threshold_pct: number, overrides: Partial<Crossing> = {}): Crossing => ({
  threshold_pct,
  peak: "beyond_horizon",
  peak_at: null,
  average: "beyond_horizon",
  average_at: null,
  earliest_at: null,
  ...overrides,
});

const cpu: ForecastSeries = {
  metric_name: "cluster_cpu_request",
  unit: "cores",
  model: "huber",
  selection: null,
  effects: [],
  without_events: null,
  accuracy: null,
  current: 350,
  capacity: 480,
  level: 356,
  level_at_end: 416,
  peak: 420,
  growth_per_day: 2,
  growth_low: 1.5,
  growth_high: 2.5,
  coverage_pct: 99,
  interval_days: 30,
  crossings: [
    crossing(70, { peak: "exceeded", average: "exceeded" }),
    crossing(80, {
      peak: "reached",
      peak_at: "2026-01-11T12:00:00Z",
      average: "reached",
      average_at: "2026-01-15T12:00:00Z",
      earliest_at: "2026-01-09T12:00:00Z",
    }),
    crossing(90),
  ],
  warnings: ["The growth cannot be told apart from zero."],
};
const pods: ForecastSeries = {
  ...cpu,
  metric_name: "cluster_pods_running",
  unit: "count",
  growth_per_day: -3,
  crossings: [crossing(80, { peak: "not_growing", average: "not_growing" })],
  warnings: [],
};

const forecast: Forecast = {
  id: "f-1",
  cluster_id: "c-1",
  display_name: "Cluster One",
  dataset: { uid: "d-1", kind: "synthetic", name: "First" },
  model: "huber",
  horizon_days: 30,
  headroom_pct: 20,
  training_start: "2025-12-04T12:00:00Z",
  origin: "2026-01-01T12:00:00Z",
  created_at: "2026-01-01T12:00:00Z",
  warnings: ["Only 20 days of history."],
  nodes: {
    current: 8,
    planned: 0,
    required: 11,
    required_upper: 12,
    additional: 3,
    resources: [
      {
        metric: "cluster_cpu_request",
        demand: 420,
        demand_upper: 440,
        per_node: 60,
        nodes: 9,
        nodes_upper: 10,
        additional_capacity: 45,
      },
      {
        metric: "cluster_pods_running",
        demand: 2100.4,
        demand_upper: 2300,
        per_node: 250,
        nodes: 11,
        nodes_upper: 12,
        additional_capacity: 0,
      },
    ],
  },
  events: [],
  series: [cpu, pods],
};

const chart: ForecastChart = {
  metric_name: "cluster_cpu_request",
  unit: "cores",
  origin: "2026-01-01T02:00:00Z",
  bucket_seconds: 3600,
  timestamps: ["00", "01", "02", "03"].map((hour) => `2026-01-01T${hour}:00:00Z`),
  observed: [100, 110, null, null],
  capacity: [200, 200, 400, 400],
  fitted: [101, 109, null, null],
  forecast: [null, null, 120, 130],
  without_events: [null, null, null, null],
  lower_80: [null, null, 110, 115],
  upper_80: [null, null, 130, 145],
  lower_95: [null, null, null, null],
  upper_95: [null, null, null, null],
};
const colors = new Proxy({}, { get: (_, token) => `color of ${String(token)}` }) as Colors;

describe("forecast chart mapping", () => {
  it("separates measurements, forecast, capacity and threshold", () => {
    const { lines, band } = forecastLines(chart, 80, 80);
    expect(lines.map(({ name, color, dashed }) => [name, color, dashed])).toEqual([
      ["Measured", "--observed", false],
      ["Model over the past", "--forecast", true],
      ["Forecast", "--forecast", false],
      ["Capacity", "--ink", false],
      ["80% of capacity", "--muted", true],
    ]);
    expect(lines[4]?.values).toEqual([160, 160, 320, 320]);
    expect(band?.upper).toBe(chart.upper_80);
  });

  it("draws the interval as a filled width above its lower bound", () => {
    const { lines, band } = forecastLines(chart, 80, 80);
    const option = buildOption(chart.timestamps, lines, "cores", colors, {
      band,
      marker: { at: chart.origin, label: "Forecast starts" },
    });
    const series = option.series as {
      stack?: string;
      areaStyle?: object;
      markLine?: { data: { xAxis: number }[] };
      data: [number, number | null][];
    }[];
    expect(series).toHaveLength(7);
    expect(series[0]?.data.map(([, value]) => value)).toEqual([null, null, 110, 115]);
    expect(series[1]?.data.map(([, value]) => value)).toEqual([null, null, 20, 30]);
    expect([series[0]?.areaStyle, series[0]?.stack]).toEqual([undefined, series[1]?.stack]);
    expect(series[2]?.markLine?.data).toMatchObject([{ xAxis: Date.parse(chart.origin) }]);

    const { formatter } = option.tooltip as {
      formatter: (params: { dataIndex: number }[]) => HTMLElement;
    };
    const content = formatter([{ dataIndex: 3 }]);
    expect(content).toHaveTextContent("80% prediction interval: 115 cores to 145 cores");
    expect(content).not.toHaveTextContent("Measured");
  });

  it("numbers events and names them while they last", () => {
    const { lines } = forecastLines(chart, 80, 80);
    const option = buildOption(chart.timestamps, lines, "cores", colors, {
      events: [
        { name: "Move", starts_at: "2026-01-01T01:00:00Z", ends_at: null },
        { name: "Test", starts_at: "2026-01-01T01:30:00Z", ends_at: "2026-01-01T03:00:00Z" },
      ],
    });
    const [first] = option.series as { markLine: { data: { label: { formatter: string } }[] } }[];
    expect(first?.markLine.data.map(({ label }) => label.formatter)).toEqual(["1", "2"]);
    const { formatter } = option.tooltip as {
      formatter: (params: { dataIndex: number }[]) => HTMLElement;
    };
    const textAt = (dataIndex: number) => formatter([{ dataIndex }]).textContent;
    expect(textAt(0)).not.toContain("Event");
    expect(textAt(1)).toContain("Event: MoveEvent: Test");
    expect(textAt(2)).toMatch(/Event: Test$/);
    expect(textAt(3)).not.toContain("Event");
  });

  it("draws no interval and no model line where there is none", () => {
    const naive = { ...chart, fitted: [null, null, null, null] };
    const { lines, band } = forecastLines(naive, 80, 95);
    expect(band).toBeUndefined();
    expect(lines.map(({ name }) => name)).not.toContain("Model over the past");
  });
});

describe("forecast wording", () => {
  it.each([
    ["exceeded", "huber", "already reached at peak hours"],
    ["beyond_horizon", "huber", "not expected within 30 days"],
    ["not_growing", "huber", "no growth, so no date"],
    ["not_growing", "naive", "assumes no growth"],
  ] as const)("describes %s with %s without a date", (peak, model, text) => {
    const sentence = headline(cpu, crossing(80, { peak }), 30, model);
    expect(sentence).toContain(text);
    expect(sentence).not.toMatch(/20\d\d/);
  });

  it("uses the threshold of the cluster only if the forecast has it", () => {
    expect(defaultThreshold(cpu, { ...cluster, cpu_warning_pct: 90 })).toBe(90);
    expect(defaultThreshold(cpu, { ...cluster, cpu_warning_pct: 77 })).toBe(80);
  });

  it("shows growth with its sign and node changes only when there are some", () => {
    expect(formatGrowth(-0.126, "cores")).toBe("−0.13 cores");
    expect(formatGrowth(4 * 1024 ** 3, "bytes")).toBe("+4 GiB");
    expect(formatGrowth(0, "count")).toBe("0");
    if (!forecast.nodes) throw new Error("no nodes");
    expect(nodesSentence(forecast.nodes, 20)).toMatch(
      /needs 11 nodes with 20% headroom\. There are 8 today\. Nodes missing: 3\. Scarcest resource: Running pods\. The upper bound .* needs 12/,
    );
    const more = { ...forecast.nodes, planned: 2, additional: 1 };
    expect(nodesSentence(more, 20)).toContain("Planned events add 2. Nodes missing: 1.");
    const enough = { ...forecast.nodes, current: 14, additional: 0 };
    expect(nodesSentence(enough, 20)).not.toContain("missing");
  });
});

describe("forecast page", () => {
  const withData: Cluster = {
    ...cluster,
    active_dataset: { uid: "d-1", kind: "synthetic", name: "First" },
  };
  const answers = {
    "/clusters": json(page([withData])),
    "/forecasts": json(page([forecast, { ...forecast, id: "f-0", model: "naive" as const }])),
    "/forecasts/f-1": json(forecast),
    "/forecasts/f-1/chart": json(chart),
  };

  it("asks for data first", async () => {
    mockApi({ "/clusters": json(page([cluster])) });
    renderApp("/forecast");
    expect(await screen.findByText("No cluster has data yet")).toBeInTheDocument();
  });

  it("starts a forecast with the chosen options", async () => {
    const sent = mockApi({
      ...answers,
      "/forecasts": json(page([])),
      "POST /forecasts": json({ ...job, type: "forecast" }, 202),
    });
    renderApp("/forecast");
    expect(await screen.findByText("No forecast yet")).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Model"), "Theil-Sen regression");
    await userEvent.selectOptions(screen.getByLabelText("Forecast horizon"), "Other");
    await userEvent.clear(screen.getByLabelText("Days ahead"));
    await userEvent.type(screen.getByLabelText("Days ahead"), "200");
    await userEvent.click(screen.getByRole("button", { name: "Calculate forecast" }));
    expect(screen.getByText("Enter whole days from 1 to 180")).toBeInTheDocument();
    expect(sent.some(({ method }) => method === "POST")).toBe(false);

    await userEvent.clear(screen.getByLabelText("Days ahead"));
    await userEvent.type(screen.getByLabelText("Days ahead"), "45");
    await userEvent.selectOptions(screen.getByLabelText("Learn from"), "Last 28 days");
    await userEvent.click(screen.getByRole("button", { name: "Calculate forecast" }));
    expect(sent).toContainEqual({
      method: "POST",
      path: "/forecasts",
      body: {
        cluster_id: "c-1",
        model: "theil_sen",
        horizon_days: 45,
        training_days: 28,
        headroom_pct: null,
        event_ids: null,
        holdout_days: 0,
      },
    });
  });

  it("shows progress, and why a calculation was refused", async () => {
    mockApi({
      ...answers,
      "/jobs": json([{ ...job, type: "forecast", subject: "c-1" }]),
      "POST /forecasts": json({ detail: "This model needs at least 14 days" }, 422),
    });
    renderApp("/forecast");
    expect(await screen.findByRole("progressbar")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Calculate forecast" }));
    expect(await screen.findByText("This model needs at least 14 days")).toBeInTheDocument();
  });

  it("shows the newest forecast with dates, warnings and nodes", async () => {
    mockApi(answers);
    renderApp("/forecast");
    expect(
      await screen.findByRole("heading", {
        name: "CPU request: 80% of capacity expected at peak hours on 11 Jan 2026, and on average on 15 Jan 2026.",
      }),
    ).toBeInTheDocument();
    expect(await screen.findByRole("img", { name: /^CPU request/ })).toBeInTheDocument();
    const legend = screen.getByRole("list", { name: "Legend" });
    expect(legend).toHaveTextContent("80% prediction interval");
    expect(screen.getByRole("list", { name: "Warnings" })).toHaveTextContent(
      "Only 20 days of history.The growth cannot be told apart from zero.",
    );
    const thresholds = screen.getByRole("table", { name: "Thresholds" });
    expect(within(thresholds).getByRole("row", { name: /^70%/ })).toHaveTextContent(
      "70%Already reachedAlready reachedAlready reached",
    );
    expect(within(thresholds).getByRole("row", { name: /^80%/ })).toHaveTextContent(
      "11 Jan 2026after 10 days15 Jan 2026after 14 days9 Jan 2026",
    );
    expect(within(thresholds).getByRole("row", { name: /^90%/ })).toHaveTextContent(
      "Not within 30 days",
    );
    const nodes = screen.getByRole("table", { name: "Worker nodes by resource" });
    expect(within(nodes).getByRole("row", { name: /^Running pods/ })).toHaveTextContent(
      "Running pods2,10025011None",
    );
    expect(screen.getAllByText("SYNTHETIC").length).toBeGreaterThan(0);
    expect(screen.getByRole("link", { name: "model performance" })).toHaveAttribute(
      "href",
      "/models?cluster=c-1",
    );
  });

  it("switches the metric and the threshold", async () => {
    const sent = mockApi(answers);
    renderApp("/forecast");
    await userEvent.selectOptions(await screen.findByLabelText("Threshold"), "90%");
    expect(
      screen.getByRole("heading", { name: /90% of capacity is not expected within 30 days/ }),
    ).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Metric"), "Running pods");
    expect(screen.getByRole("heading", { name: /^Running pods: no growth/ })).toBeInTheDocument();
    expect(screen.getByText("No growth", { selector: "td:nth-child(2) span" })).toBeInTheDocument();
    await waitFor(() => {
      expect(sent.at(-1)?.path).toBe(
        "/forecasts/f-1/chart?metric=cluster_pods_running&history_days=30",
      );
    });
  });

  const migration: BusinessEvent = {
    id: 5,
    cluster_id: "c-1",
    name: "Migration",
    description: null,
    kind: "step",
    starts_at: "2026-01-01T01:00:00Z",
    ends_at: null,
    repeat_days: null,
    impacts: { cluster_cpu_request: 100 },
    hypothetical: false,
  };

  it("sends the chosen events, with what-if events only on request", async () => {
    const sent = mockApi({
      ...answers,
      "/forecasts": json(page([])),
      "/events": json([migration, { ...migration, id: 6, name: "New team", hypothetical: true }]),
      "POST /forecasts": json({ ...job, type: "forecast" }, 202),
    });
    renderApp("/forecast");
    const whatIf = await screen.findByRole("checkbox", { name: /^New team/ });
    expect(whatIf).not.toBeChecked();
    expect(screen.getByRole("checkbox", { name: /^Migration/ })).toBeChecked();
    await userEvent.click(whatIf);
    await userEvent.selectOptions(screen.getByLabelText("Start the forecast"), "14");
    await userEvent.click(screen.getByRole("button", { name: "Calculate forecast" }));
    expect(sent.find(({ method }) => method === "POST")?.body).toMatchObject({
      model: "auto",
      event_ids: [5, 6],
      holdout_days: 14,
    });
  });

  it("explains the choice, the events and the comparison with later data", async () => {
    const series: ForecastSeries = {
      ...cpu,
      selection: { evidence: "limited", reason: "It was 20% better." },
      effects: [
        { event_id: 5, name: "Migration", amount: 60, estimated: true, low: 55, high: 66 },
        { event_id: 6, name: "New team", amount: -5, estimated: false, low: null, high: null },
      ],
      without_events: {
        level: 350,
        peak: 460,
        growth_per_day: 3,
        crossings: [crossing(80, { peak: "reached", peak_at: "2026-01-05T12:00:00Z" })],
      },
      accuracy: {
        hours: 48,
        until: "2026-01-03T12:00:00Z",
        mae: 8,
        wape: 2.5,
        bias: -6,
        coverage_80: 75,
        coverage_95: null,
      },
    };
    mockApi({
      ...answers,
      "/forecasts/f-1": json({ ...forecast, model: "auto", events: [migration], series: [series] }),
      "/forecasts/f-1/chart": json({ ...chart, without_events: [null, null, 115, 118] }),
    });
    renderApp("/forecast");
    expect(await screen.findByRole("heading", { name: "Why Huber regression" })).toBeVisible();
    expect(screen.getByText(/Few tests/)).toBeInTheDocument();
    const compared = screen.getByRole("table", { name: "Forecast with and without events" });
    expect(within(compared).getByRole("row", { name: /^Without events/ })).toHaveTextContent(
      "Without events+3 cores460 cores5 Jan 2026",
    );
    const effects = screen.getByRole("table", { name: "Effects of events" });
    expect(within(effects).getByRole("row", { name: /^Migration/ })).toHaveTextContent(
      "Migration+60 cores+55 cores to +66 coresEstimated from measurements",
    );
    expect(within(effects).getByRole("row", { name: /^New team/ })).toHaveTextContent(
      "−5 coresNoneAs registered",
    );
    expect(screen.getByText("6 cores too low")).toBeInTheDocument();
    expect(await screen.findByRole("list", { name: "Events in the chart" })).toHaveTextContent(
      "1 Migration, 1 Jan 2026",
    );
    expect(screen.getByRole("list", { name: "Legend" })).toHaveTextContent(
      "Forecast without events",
    );
  });

  it("does not guess a node count", async () => {
    mockApi({ ...answers, "/forecasts/f-1": json({ ...forecast, nodes: null }) });
    renderApp("/forecast");
    expect(await screen.findByText("Not calculated")).toBeInTheDocument();
  });

  it("deletes a stored forecast", async () => {
    const sent = mockApi({
      ...answers,
      "DELETE /forecasts/f-0": () => Promise.resolve(new Response(null, { status: 204 })),
    });
    renderApp("/forecast");
    await userEvent.click(await screen.findByRole("button", { name: /^Delete Naive/ }));
    expect(sent).toContainEqual({ method: "DELETE", path: "/forecasts/f-0", body: undefined });
    await waitFor(() => {
      expect(sent.filter(({ path }) => path.startsWith("/forecasts?"))).toHaveLength(2);
    });
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});
