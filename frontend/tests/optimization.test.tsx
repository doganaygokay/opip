import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type {
  Advice,
  Cluster,
  ContainerUsage,
  OptimizationRun,
  OptimizationSummary,
  Recommendation,
  RecommendationDetail,
  ResourceTotals,
  UsageStatistics,
} from "../src/types/api";
import { filtersFrom, flagsOf, gainText, reasonText, usageLines } from "../src/utils/optimization";
import { cluster, job, json, mockApi, page, renderApp } from "./helpers";

vi.mock("../src/components/Chart", () => ({
  default: ({ label }: { label: string }) => <div role="img" aria-label={label} />,
}));

const GIB = 1024 ** 3;
const MIB = 1024 ** 2;
const START = "2026-01-01T00:00:00Z";
const END = "2026-01-29T00:00:00Z";
const withData: Cluster = {
  ...cluster,
  active_dataset: { uid: "d-1", kind: "synthetic", name: "First" },
};

const run: OptimizationRun = {
  id: "r-1",
  cluster_id: "c-1",
  display_name: "Cluster One",
  environment: "TEST",
  dataset: { uid: "d-1", kind: "synthetic", name: "First" },
  period_start: START,
  period_end: END,
  cpu_margin_pct: 20,
  memory_margin_pct: 30,
  min_coverage_pct: 90,
  critical: ["payments-*"],
  created_at: END,
};
const totals: ResourceTotals = {
  request: 12,
  recommended: 8,
  freed: 5,
  added: 1,
  freed_by_risk: { low: 3, medium: 0, high: 2 },
  by_decision: { reduce: 2, increase: 1, keep: 0, none: 0 },
};
const summary: OptimizationSummary = {
  kind: "synthetic",
  runs: [run],
  containers: 3,
  workloads: 2,
  cpu: totals,
  memory: { ...totals, request: 12 * GIB, recommended: 12 * GIB, freed: 0, added: 0 },
  cluster_cpu_request: 48,
  cluster_memory_request: null,
  throttled: 1,
  oom_risk: 0,
  no_recommendation: 0,
  namespaces: [
    {
      cluster_id: "c-1",
      namespace: "shop-dev",
      containers: 3,
      cpu_request: 12,
      cpu_gain: 4,
      memory_request: 12 * GIB,
      memory_gain: -GIB,
    },
  ],
};

const usage = (value: number): UsageStatistics => ({
  mean: value / 2,
  minimum: 0,
  p50: value / 2,
  p75: value / 2,
  p90: value / 2,
  p95: value,
  p99: value,
  maximum: value,
  deviation: 0,
  startup: null,
});
const cpu: Advice = {
  request: 1,
  limit: 2,
  decision: "reduce",
  reason: "below_request",
  recommended: 0.25,
  recommended_limit: null,
  risk: "high",
  flags: ["autoscaled", "critical"],
  usage: usage(0.2),
  gain: 2.25,
};
const memory: Advice = {
  request: 512 * MIB,
  limit: 4 * GIB,
  decision: "keep",
  reason: "oom_kills",
  recommended: 512 * MIB,
  recommended_limit: GIB,
  risk: null,
  flags: ["critical", "oom_kills"],
  usage: usage(400 * MIB),
  gain: 0,
};
const item: Recommendation = {
  id: 7,
  cluster_id: "c-1",
  namespace: "shop-dev",
  workload_kind: "Deployment",
  workload_name: "basket",
  container: "app",
  replicas: 3,
  autoscaled: true,
  critical: true,
  days: 28,
  coverage_pct: 99.999,
  restarts: 4,
  oom_kills: 2,
  throttled_mean: 0.01,
  throttled_p95: 0.1,
  cpu,
  memory,
};
const detail: RecommendationDetail = { ...item, run, yaml: "kind: Deployment\n" };
const measured: ContainerUsage = {
  bucket_seconds: 7200,
  timestamps: [START, END],
  cpu_average: [0.1, null],
  cpu_busiest: [0.2, null],
  memory_average: [null, null],
  memory_busiest: [null, null],
};

const endpoints = {
  "/clusters": json(page([withData])),
  "/optimization/summary": json(summary),
  "/optimization/recommendations": json({ ...page([item]), total: 60 }),
  "/optimization/recommendations/7": json(detail),
  "/optimization/recommendations/7/usage": json(measured),
};

describe("optimization helpers", () => {
  it("turns the address into filters of the API", () => {
    const from = (query: string, scope = "c-1") => filtersFrom(new URLSearchParams(query), scope);
    expect(from("resource=memory&min_gain=2&id=7")).toEqual({
      cluster_id: "c-1",
      resource: "memory",
      min_gain: String(2 * GIB),
    });
    expect(from("resource=cpu&min_gain=0.5").min_gain).toBe("0.5");
    // Without a resource the amount has no unit.
    expect(from("min_gain=2")).toEqual({ cluster_id: "c-1" });
    expect(from("risk=high", "_real")).toEqual({ kind: "real", risk: "high" });
  });

  it("writes gains with their sign and keeps zero plain", () => {
    expect(gainText("cpu", 0.25)).toBe("+0.25 cores");
    expect(gainText("cpu", -12.34)).toBe("−12.3 cores");
    expect(gainText("memory", -2 * GIB)).toBe("−2 GiB");
    expect(gainText("memory", 0)).toBe("0");
  });

  it("explains the same reason differently for CPU and memory, and shows a flag once", () => {
    expect(reasonText("cpu", "throttled")).toMatch(/Raise the limit first/);
    expect(reasonText("memory", "fits")).toBe(reasonText("cpu", "fits"));
    expect(flagsOf(item)).toEqual(["autoscaled", "critical", "oom_kills"]);
  });

  it("draws only what was measured or set", () => {
    expect(usageLines(measured, "cpu", cpu).map(({ name }) => name)).toEqual([
      "Busiest replica",
      "Average of the replicas",
      "Request",
      "Recommended request",
      "Limit",
    ]);
    const unset = { ...memory, request: null, recommended: null, limit: null };
    expect(usageLines(measured, "memory", unset)).toEqual([]);
  });
});

describe("optimization page", () => {
  it("asks for data first", async () => {
    mockApi();
    renderApp("/optimization");
    expect(await screen.findByText("No cluster has data yet")).toBeInTheDocument();
  });

  it("starts an analysis with the chosen margins", async () => {
    const sent = mockApi({
      ...endpoints,
      "/optimization/summary": json({ ...summary, runs: [] }),
      "POST /optimization/runs": json({ ...job, type: "optimize", status: "queued" }, 202),
    });
    renderApp("/optimization");
    expect(await screen.findByText("No analysis yet")).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("CPU safety margin"), "50%");
    const critical = screen.getByLabelText("Critical namespaces");
    await userEvent.type(critical, "Not valid");
    expect(screen.getByText(/^Not is not a namespace/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Analyse workloads" }));
    expect(sent.some(({ method }) => method === "POST")).toBe(false);

    await userEvent.clear(critical);
    await userEvent.type(critical, "payments-*, core");
    await userEvent.click(screen.getByRole("button", { name: "Analyse workloads" }));
    await waitFor(() => {
      expect(sent.find(({ method }) => method === "POST")?.body).toEqual({
        cluster_id: "c-1",
        days: 28,
        cpu_margin_pct: 50,
        memory_margin_pct: 20,
        critical_namespaces: ["payments-*", "core"],
      });
    });
  });

  it("shows totals per resource, labels their source and does not call them savings", async () => {
    mockApi(endpoints);
    renderApp("/optimization");
    const section = await screen.findByRole("region", { name: "Totals" });
    expect(within(section).getByText("3 containers in 2 workloads")).toBeInTheDocument();
    expect(within(section).getByText("SYNTHETIC")).toBeInTheDocument();
    expect(within(section).getByText(/hold 25% of everything requested/)).toBeInTheDocument();
    expect(within(section).getByText(/neither unused physical CPU nor money/)).toBeInTheDocument();
    expect(
      within(section).getByText("Low risk: 3 cores, Medium risk: 0 cores, High risk: 2 cores"),
    ).toBeInTheDocument();

    const row = await screen.findByRole("row", { name: /basket/ });
    expect(row).toHaveTextContent("1 cores to 0.25 cores");
    expect(row).toHaveTextContent("+2.25 cores in total");
    expect(row).toHaveTextContent("High risk");
    expect(row).toHaveTextContent("99.99% of 28 days");
    expect(row).toHaveTextContent("3 things to check");
  });

  it("filters, pages and exports what is shown", async () => {
    const sent = mockApi(endpoints);
    renderApp("/optimization");
    const lists = () =>
      sent.filter(({ path }) => path.startsWith("/optimization/recommendations?"));
    await screen.findByRole("row", { name: /basket/ });
    expect(screen.getByText("1 to 1 of 60")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    await waitFor(() => {
      expect(lists().at(-1)?.path).toContain("offset=25");
    });

    expect(screen.getByRole("button", { name: /^0 At risk/ })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: /Request too little CPU/ }));
    await waitFor(() => {
      expect(lists().at(-1)?.path).toMatch(
        /resource=cpu&decision=increase&sort=cpu_shortage&limit=25&offset=0$/,
      );
    });
    const gain = await screen.findByLabelText("Lowest gain");
    await userEvent.type(gain, "0,5{Enter}");
    await waitFor(() => {
      expect(lists().at(-1)?.path).toContain("min_gain=0.5");
    });
    expect(await screen.findByRole("link", { name: "Export YAML" })).toHaveAttribute(
      "href",
      "/api/v1/optimization/export.yaml?cluster_id=c-1&resource=cpu&decision=increase&min_gain=0.5&sort=cpu_shortage",
    );
    await userEvent.click(screen.getByRole("button", { name: "Clear filters" }));
    await waitFor(() => {
      expect(lists().at(-1)?.path).not.toContain("resource");
    });
  });

  it("offers no patch for several clusters at once", async () => {
    mockApi(endpoints);
    renderApp("/optimization?cluster=_synthetic");
    await screen.findByRole("row", { name: /basket/ });
    expect(screen.getByRole("link", { name: "Export CSV" })).toHaveAttribute(
      "href",
      "/api/v1/optimization/export.csv?kind=synthetic",
    );
    expect(screen.queryByRole("link", { name: "Export YAML" })).not.toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "All real clusters" })).not.toBeInTheDocument();
  });

  it("explains one recommendation and copies its patch", async () => {
    mockApi(endpoints);
    renderApp("/optimization");
    await userEvent.click(await screen.findByRole("button", { name: /basket/ }));
    expect(await screen.findByText("Usage stays well below the request.")).toBeInTheDocument();
    expect(screen.getByText(/An autoscaler that aims at a share/)).toBeInTheDocument();
    expect(screen.getByText(/must not get less/)).toBeInTheDocument();
    expect(screen.getByText(/lower limit is a suggestion only/)).toBeInTheDocument();
    expect(screen.getByText("3, changing often")).toBeInTheDocument();
    expect(
      await screen.findByRole("img", { name: /^CPU per replica over time/ }),
    ).toBeInTheDocument();
    const p95 = screen.getByRole("row", { name: /^P95/ });
    expect(p95).toHaveTextContent("0.2 cores");
    expect(screen.getByText(/OPIP cannot change a cluster/)).toBeInTheDocument();

    await userEvent.setup().click(screen.getByRole("button", { name: "Copy YAML" }));
    expect(await screen.findByText("Copied")).toBeInTheDocument();
    expect(await navigator.clipboard.readText()).toBe("kind: Deployment\n");

    await userEvent.click(screen.getByRole("button", { name: "Back to the list" }));
    expect(await screen.findByRole("row", { name: /basket/ })).toBeInTheDocument();
  });
});
