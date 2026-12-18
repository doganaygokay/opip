import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type {
  Backtest,
  BacktestScores,
  BusinessEvent,
  Cluster,
  ModelScore,
} from "../src/types/api";
import { eventToForm, formToEvent, impactText, NEW_EVENT, periodText } from "../src/utils/events";
import { comparisonLines, errorLines, formatError, testsText } from "../src/utils/performance";
import { cluster, job, json, mockApi, page, renderApp } from "./helpers";

vi.mock("../src/components/Chart", () => ({
  default: ({ label }: { label: string }) => <div role="img" aria-label={label} />,
}));

const withData: Cluster = {
  ...cluster,
  active_dataset: { uid: "d-1", kind: "synthetic", name: "First" },
};
const GIB = 1024 ** 3;

const event: BusinessEvent = {
  id: 5,
  cluster_id: "c-1",
  name: "Migration",
  description: null,
  kind: "step",
  starts_at: "2026-01-05T10:00:00.000Z",
  ends_at: null,
  repeat_days: null,
  impacts: { cluster_cpu_request: 100, cluster_memory_request: 200 * GIB },
  hypothetical: false,
};

describe("event form", () => {
  it("translates an event to the form and back without changes", () => {
    const { errors, body } = formToEvent("c-1", eventToForm(event));
    expect(errors).toEqual({});
    expect({ id: 5, ...body }).toEqual(event);
  });

  it("names what is missing for each type", () => {
    const fields = (values: Partial<typeof NEW_EVENT>) =>
      Object.keys(formToEvent("c-1", { ...NEW_EVENT, name: "A", ...values }).errors);
    const starts = "2026-01-05T10:00";
    expect(Object.keys(formToEvent("c-1", NEW_EVENT).errors)).toEqual(["name", "starts"]);
    expect(fields({ starts })).toEqual([]);
    expect(fields({ starts, kind: "pulse" })).toEqual(["ends"]);
    expect(fields({ starts, kind: "pulse", ends: "2026-01-05T09:00" })).toEqual(["ends"]);
    expect(fields({ starts, kind: "seasonal", ends: "2026-01-06T09:00" })).toEqual(["repeat"]);
    expect(fields({ starts, kind: "capacity", nodes: "1.5" })).toEqual(["nodes"]);
    expect(fields({ starts, impacts: { cluster_cpu_request: "many" } })).toEqual([
      "cluster_cpu_request",
    ]);
  });

  it("drops values that do not belong to the type", () => {
    const { body } = formToEvent("c-1", {
      ...eventToForm(event),
      kind: "capacity",
      nodes: "-2",
      repeat: "7",
    });
    expect([body.impacts, body.repeat_days]).toEqual([{ cluster_workers_total: -2 }, null]);
  });

  it("describes changes and periods", () => {
    expect(impactText(event.impacts, "step", "")).toBe(
      "CPU request +100 cores, Memory request +200 GiB",
    );
    expect(impactText({ cluster_workers_total: -1 }, "capacity", "")).toBe("−1 worker node");
    expect(impactText({ cluster_cpu_request: 2 }, "ramp", "")).toBe("CPU request +2 cores a day");
    expect(impactText({}, "step", "Not stated")).toBe("Not stated");
    expect(periodText(event)).toMatch(/^From 5 Jan 2026/);
    expect(periodText({ ...event, ends_at: "2026-01-06T10:00:00Z", repeat_days: 30 })).toMatch(
      / to 6 Jan 2026.*, again every 30 days$/,
    );
  });
});

describe("events page", () => {
  const answers = { "/clusters": json(page([withData])), "/events": json([event]) };

  it("registers an event", async () => {
    const sent = mockApi({ ...answers, "/events": json([]), "POST /events": json(event, 201) });
    renderApp("/events");
    expect(await screen.findByText("No events yet")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "New event" }));
    await userEvent.click(screen.getByRole("button", { name: "Register event" }));
    expect(screen.getByText("Enter a name")).toBeInTheDocument();
    expect(sent.some(({ method }) => method === "POST")).toBe(false);

    await userEvent.type(screen.getByLabelText("Name"), "Migration");
    await userEvent.type(screen.getByLabelText("Start"), "2026-01-05T10:00");
    await userEvent.type(screen.getByLabelText("CPU request (cores)"), "100");
    await userEvent.type(screen.getByLabelText("Memory request (GiB)"), "200");
    await userEvent.click(screen.getByRole("checkbox", { name: /^What-if only/ }));
    await userEvent.click(screen.getByRole("button", { name: "Register event" }));
    expect(sent.find(({ method }) => method === "POST")).toEqual({
      method: "POST",
      path: "/events",
      body: {
        cluster_id: "c-1",
        name: "Migration",
        description: null,
        kind: "step",
        starts_at: new Date("2026-01-05T10:00").toISOString(),
        ends_at: null,
        repeat_days: null,
        impacts: { cluster_cpu_request: 100, cluster_memory_request: 200 * GIB },
        hypothetical: true,
      },
    });
    await waitFor(() => {
      expect(screen.queryByRole("heading", { name: "New event" })).not.toBeInTheDocument();
    });
  });

  it("opens the form with a suggestion, and registers nothing by itself", async () => {
    const sent = mockApi({
      ...answers,
      "/events/suggestions": json([
        {
          kind: "pulse",
          starts_at: "2026-01-08T10:00:00Z",
          ends_at: "2026-01-11T10:00:00Z",
          changes: { cluster_cpu_request: 42 },
        },
      ]),
    });
    renderApp("/events");
    const table = await screen.findByRole("table", { name: "Unusual days" });
    expect(table).toHaveTextContent("Temporary changeCPU request +42 cores");
    await userEvent.click(within(table).getByRole("button", { name: /^Register the change/ }));
    expect(screen.getByLabelText("Type")).toHaveValue("pulse");
    expect(screen.getByLabelText("End")).not.toHaveValue("");
    expect(sent.every(({ method }) => method === "GET")).toBe(true);
  });

  it("changes and deletes an event", async () => {
    const sent = mockApi({
      ...answers,
      "PUT /events/5": json({ detail: "The end must be after the start" }, 422),
      "DELETE /events/5": () => Promise.resolve(new Response(null, { status: 204 })),
    });
    renderApp("/events");
    await userEvent.click(await screen.findByRole("button", { name: "Edit Migration" }));
    expect(screen.getByLabelText("Memory request (GiB)")).toHaveValue("200");
    await userEvent.click(screen.getByRole("button", { name: "Save event" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("The end must be after the start");
    await userEvent.click(screen.getByRole("button", { name: "Delete Migration" }));
    expect(sent.some(({ method }) => method === "DELETE")).toBe(false);
    await userEvent.click(screen.getByRole("button", { name: "Delete event", hidden: true }));
    expect(sent.some(({ method, path }) => method === "DELETE" && path === "/events/5")).toBe(true);
  });
});

const score = (overrides: Partial<ModelScore>): ModelScore => ({
  model: "huber",
  training_days: null,
  windows: 14,
  independent: 4,
  evidence: "sufficient",
  observations: 2352,
  mae: 4.256,
  rmse: 5,
  mape: null,
  wape: 1.25,
  mase: 0.5,
  bias: -1.2,
  coverage_80: 76.4,
  coverage_95: null,
  autocorrelation: 0.62,
  quantiles: [-9, -3, -1, 2, 6],
  tests: [
    {
      origin: "2026-01-01T00:00:00Z",
      mae: 4,
      bias: -1,
      last_day: "2026-01-07T00:00:00Z",
      predicted: 310,
      actual: 312,
    },
    {
      origin: "2026-01-04T00:00:00Z",
      mae: 5,
      bias: -1,
      last_day: "2026-01-10T00:00:00Z",
      predicted: 320,
      actual: null,
    },
  ],
  ...overrides,
});

const selection = (horizon_days: number, evidence: "sufficient" | "limited" | "none") => ({
  metric_name: "cluster_cpu_request",
  horizon_days,
  model: "huber" as const,
  evidence,
  reason: "Its average error was 40% lower.",
});

const backtest: Backtest = {
  id: "b-1",
  cluster_id: "c-1",
  display_name: "Cluster One",
  dataset: { uid: "d-1", kind: "synthetic", name: "First" },
  data_start: "2025-10-01T00:00:00Z",
  data_end: "2026-01-20T00:00:00Z",
  events: ["Migration"],
  created_at: "2026-01-20T01:00:00Z",
  coverage: { cluster_cpu_request: 98.5, cluster_pods_running: 98 },
  selections: [selection(7, "sufficient"), selection(30, "limited"), selection(90, "none")],
};

const scores: BacktestScores = {
  metric_name: "cluster_cpu_request",
  unit: "cores",
  horizon_days: 7,
  models: [score({ model: "naive", mae: 20 }), score({})],
  training_windows: [score({ training_days: 14 }), score({ training_days: 28 })],
};

describe("performance figures", () => {
  it("puts predictions next to measurements, with gaps where nothing was measured", () => {
    const { timestamps, lines } = comparisonLines(score({}), 7);
    expect(timestamps).toEqual(["2026-01-07T00:00:00Z", "2026-01-10T00:00:00Z"]);
    expect(lines.map(({ color, values }) => [color, values])).toEqual([
      ["--observed", [312, null]],
      ["--forecast", [310, 320]],
    ]);
  });

  it("keeps the colour of a model when others are missing", () => {
    const colorOf = (models: ModelScore[]) =>
      errorLines(models).lines.find(({ name }) => name === "Huber regression")?.color;
    expect(colorOf(scores.models)).toBe(colorOf([score({})]));
  });

  it("formats errors and the number of tests", () => {
    expect(formatError(-1.2345, "cores")).toBe("−1.23 cores");
    expect(formatError(3 * GIB, "bytes")).toBe("3 GiB");
    expect(testsText(score({}))).toBe("14 overlapping tests, worth about 4 separate ones");
    expect(testsText(score({ windows: 5, independent: 5 }))).toBe("5 tests");
  });
});

describe("model performance page", () => {
  const answers = {
    "/clusters": json(page([withData])),
    "/models/performance": json(page([backtest])),
    "/models/performance/b-1": json(backtest),
    "/models/performance/b-1/scores": json(scores),
  };

  it("starts a test and shows why one was refused", async () => {
    const sent = mockApi({
      "/clusters": json(page([withData])),
      "POST /models/performance": json({ detail: "Testing needs at least 22 days" }, 422),
    });
    renderApp("/models");
    expect(await screen.findByText("No test yet")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("checkbox"));
    await userEvent.click(screen.getByRole("button", { name: "Start test" }));
    expect(sent.find(({ method }) => method === "POST")?.body).toEqual({
      cluster_id: "c-1",
      use_events: false,
    });
    expect(await screen.findByText("Testing needs at least 22 days")).toBeInTheDocument();
  });

  it("allows one test at a time", async () => {
    mockApi({ ...answers, "/jobs": json([{ ...job, type: "backtest", subject: "c-1" }]) });
    renderApp("/models");
    expect(await screen.findByRole("progressbar")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Start test" })).toBeDisabled();
  });

  it("shows the chosen model, its reason and all errors", async () => {
    mockApi(answers);
    renderApp("/models");
    expect(
      await screen.findByRole("heading", { name: "Huber regression for 7 days ahead" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Its average error was 40% lower.")).toBeInTheDocument();
    const errors = await screen.findByRole("table", { name: "Errors by model" });
    expect(within(errors).getByRole("row", { name: /^Huber/ })).toHaveTextContent(
      "Huber regression (chosen)4.26 cores1.3%5 coresNone0.50−1.2 cores76.4%None",
    );
    expect(await screen.findByRole("img", { name: /^Predicted and measured/ })).toBeInTheDocument();
    const distribution = screen.getByRole("table", { name: "Distribution of hourly errors" });
    expect(within(distribution).getByRole("row", { name: /^Huber/ })).toHaveTextContent(
      "−9 cores−3 cores−1 cores2 cores6 cores0.62",
    );
    expect(
      within(screen.getByRole("table", { name: "Errors by training window" })).getAllByRole("row"),
    ).toHaveLength(3);
    expect(screen.getAllByText("SYNTHETIC").length).toBeGreaterThan(0);
    expect(screen.getByText(/do not show how well the models work on a real/)).toBeInTheDocument();
  });

  it("marks weak evidence, and shows no figures for an untested horizon", async () => {
    const sent = mockApi(answers);
    renderApp("/models");
    const horizon = await screen.findByLabelText("Forecast horizon");
    await userEvent.selectOptions(horizon, "30 days (few tests)");
    expect(await screen.findByText(/the choice may change with more history/)).toBeInTheDocument();
    await waitFor(() => {
      expect(sent.at(-1)?.path).toBe(
        "/models/performance/b-1/scores?metric=cluster_cpu_request&horizon_days=30",
      );
    });
    await userEvent.selectOptions(horizon, "90 days (not tested)");
    expect(
      screen.getByRole("heading", { name: "Forecasts 90 days ahead cannot be tested yet" }),
    ).toBeInTheDocument();
    expect(screen.queryByRole("table", { name: "Errors by model" })).not.toBeInTheDocument();
  });
});
