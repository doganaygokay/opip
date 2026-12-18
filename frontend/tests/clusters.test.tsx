import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { cluster, json, mockApi, noClusters, page, quality, renderApp, summary } from "./helpers";

describe("cluster management", () => {
  it("shows a loading state", () => {
    mockApi({ "/clusters": () => new Promise<Response>(() => undefined) });
    renderApp("/settings/clusters");
    expect(screen.getByRole("status")).toHaveTextContent("Loading clusters");
  });

  it("shows the error and recovers on retry", async () => {
    let attempts = 0;
    mockApi({
      "/clusters": () =>
        ++attempts === 1 ? json({ detail: "Database is unavailable" }, 503)() : json(noClusters)(),
    });
    renderApp("/settings/clusters");
    expect(await screen.findByRole("alert")).toHaveTextContent("Database is unavailable");
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("No clusters yet")).toBeInTheDocument();
  });

  it("lists clusters and enables one", async () => {
    const sent = mockApi({
      "/clusters": json(page([cluster])),
      "PATCH /clusters/c-1": json({ ...cluster, enabled: true }),
    });
    renderApp("/settings/clusters");
    const row = (await screen.findByRole("rowheader", { name: /^Cluster One/ })).closest("tr");
    expect(row).toHaveTextContent("c-1TESTpair4.20/data/incoming/c-1Disabled");
    await userEvent.click(screen.getByRole("button", { name: "Enable Cluster One" }));
    expect(sent).toContainEqual({
      method: "PATCH",
      path: "/clusters/c-1",
      body: { enabled: true },
    });
  });

  it("deletes only a cluster without data, after asking", async () => {
    const dataset = { uid: "1", name: "Collected", kind: "real" };
    const sent = mockApi({
      "/clusters": json(
        page([cluster, { ...cluster, id: 2, display_name: "Full", active_dataset: dataset }]),
      ),
      "DELETE /clusters/c-1": () => Promise.resolve(new Response(null, { status: 204 })),
    });
    renderApp("/settings/clusters");
    await userEvent.click(await screen.findByRole("button", { name: "Delete Cluster One" }));
    expect(screen.queryByRole("button", { name: "Delete Full" })).not.toBeInTheDocument();
    expect(sent.some(({ method }) => method === "DELETE")).toBe(false);
    await userEvent.click(screen.getByRole("button", { name: "Delete cluster" }));
    await waitFor(() => {
      expect(sent.some(({ method }) => method === "DELETE")).toBe(true);
    });
  });
});

describe("cluster form", () => {
  it("explains what is missing and sends nothing", async () => {
    const sent = mockApi();
    renderApp("/settings/clusters/_new");
    await userEvent.type(screen.getByLabelText("Identifier"), "Not Valid");
    await userEvent.clear(screen.getByLabelText("CPU warning (%)"));
    await userEvent.click(screen.getByRole("button", { name: "Add cluster" }));
    expect(await screen.findByText("Enter a name")).toBeInTheDocument();
    expect(screen.getByText(/Use 1 to 63 lowercase letters/)).toBeInTheDocument();
    expect(screen.getByText("Enter a number")).toBeInTheDocument();
    expect(screen.getByLabelText("Name")).toBeInvalid();
    expect(sent.some(({ method }) => method === "POST")).toBe(false);
  });

  it("adds a cluster with a folder chosen by browsing", async () => {
    const root = "/data/incoming";
    const sent = mockApi({
      "/folders": json({
        root,
        path: root,
        folders: [{ name: "real-01", path: `${root}/real-01`, has_batches: true }],
        truncated: false,
      }),
      "POST /clusters": json(cluster, 201),
    });
    renderApp("/settings/clusters/_new");
    await userEvent.type(screen.getByLabelText("Name"), "Real one");
    await userEvent.type(screen.getByLabelText("Identifier"), "real-01");
    await userEvent.click(screen.getByRole("button", { name: "Add cluster" }));
    expect(await screen.findByText(/Choose the folder/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Browse" }));
    const picker = screen.getByRole("region", { name: "Browse folders" });
    expect(await within(picker).findByRole("button", { name: "Use this folder" })).toBeDisabled();
    await userEvent.click(within(picker).getByRole("button", { name: /real-01/ }));
    expect(sent.at(-1)?.path).toBe("/folders?path=%2Fdata%2Fincoming%2Freal-01");
    await userEvent.click(await within(picker).findByRole("button", { name: "Close" }));
    await userEvent.type(screen.getByLabelText("Folder"), `${root}/real-01`);
    await userEvent.click(screen.getByRole("button", { name: "Add cluster" }));

    await screen.findByRole("heading", { level: 1, name: "Cluster management" });
    const { body } = sent.find(({ method }) => method === "POST") ?? {};
    expect(body).toMatchObject({
      cluster_id: "real-01",
      source_type: "local_folder",
      folder_path: `${root}/real-01`,
      cpu_warning_pct: 80,
      hardware: null,
    });
  });

  it("shows why the backend refused a change", async () => {
    mockApi({
      "/clusters/c-1": json(cluster),
      "PATCH /clusters/c-1": json(
        { detail: [{ loc: ["body", "timezone"], msg: "Value error, Unknown timezone" }] },
        422,
      ),
    });
    renderApp("/settings/clusters/c-1");
    expect(await screen.findByLabelText("Identifier")).toHaveAttribute("readonly");
    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("timezone: Unknown timezone");
  });

  it("tests the saved folder, not unsaved changes", async () => {
    mockApi({
      "/clusters/c-1": json(cluster),
      "POST /clusters/c-1/test-source": json({
        ok: false,
        message: "The folder does not exist.",
        folder_path: "/data/incoming/c-1",
        batches_found: 0,
      }),
    });
    renderApp("/settings/clusters/c-1");
    await userEvent.click(await screen.findByRole("button", { name: "Test data source" }));
    expect(await screen.findByText("The folder does not exist.")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Folder"), "x");
    expect(screen.getByRole("button", { name: "Test data source" })).toBeDisabled();
  });
});

describe("measured values", () => {
  it("shows latest values, the warning and the synthetic label", async () => {
    mockApi({ "/metrics/summary": json([summary]) });
    renderApp();
    const region = await screen.findByRole("region", { name: "Synthetic clusters" });
    expect(within(region).getAllByText("SYNTHETIC")).toHaveLength(2);
    expect(within(region).getByText("90 cores of 100 cores")).toBeInTheDocument();
    expect(within(region).getByText("Above 80%")).toBeInTheDocument();
    // Memory and pods were not measured: no data, never zero.
    expect(within(region).queryByText("0")).not.toBeInTheDocument();
    expect(within(region).getAllByText("No data").length).toBeGreaterThanOrEqual(4);
  });

  it("never adds real and synthetic clusters together", async () => {
    const real = {
      ...summary,
      cluster_id: "r-1",
      dataset: { uid: "d-2", kind: "real", name: "Collected" },
      values: { cluster_cpu_request: 5, cluster_cpu_allocatable: 10, cluster_pods_running: 7 },
    };
    mockApi({ "/metrics/summary": json([summary, real]) });
    renderApp();
    const region = await screen.findByRole("region", { name: "Real clusters" });
    expect(within(region).getByText("5 cores")).toBeInTheDocument();
    expect(within(region).queryByText("SYNTHETIC")).not.toBeInTheDocument();
    expect(within(region).getByText("7, capacity not measured")).toBeInTheDocument();
    expect(screen.queryByText("95 cores")).not.toBeInTheDocument();
  });

  it("shows the details of one cluster", async () => {
    mockApi({
      "/clusters/c-1": json(cluster),
      "/metrics/summary": json([summary]),
      "/data-quality": json([quality]),
    });
    renderApp("/clusters/c-1");
    expect(
      await screen.findByRole("meter", { name: /CPU request of Cluster One/ }),
    ).toHaveAttribute("aria-valuetext", "90%");
    expect(await screen.findByText("79.16%, below 90%")).toBeInTheDocument();
  });
});

it("reports every data quality problem", async () => {
  mockApi({ "/data-quality": json([quality]) });
  renderApp("/data/quality");
  expect(await screen.findByText("19 of 24")).toBeInTheDocument();
  expect(screen.getByText("Stale")).toBeInTheDocument();
  expect(screen.getByText(/1 gap without any data/)).toBeInTheDocument();
  expect(screen.getByText("cluster_cpu_usage")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "1" })).toHaveAttribute(
    "href",
    "/data/history?cluster=c-1&status=rejected",
  );
});

it("imports a folder and explains a rejected batch", async () => {
  const batch = {
    id: 9,
    batch_id: "b-9",
    cluster_id: "c-1",
    source: "real",
    status: "rejected",
    reason: "checksum differs",
    records_read: 2,
    records_imported: 0,
    records_duplicate: 0,
    records_invalid: 1,
    started_at: "2026-01-01T00:00:00Z",
    finished_at: "2026-01-01T00:00:01Z",
    job_id: null,
  };
  const sent = mockApi({
    "/clusters": json(page([{ ...cluster, enabled: true }])),
    "POST /imports": json({}, 202),
    "/imports": json(page([batch])),
    "/imports/9": json({
      ...batch,
      files: [],
      invalid_samples: [{ file: "a.jsonl.gz", line: 3, reason: "not valid JSON" }],
    }),
  });
  const { unmount } = renderApp("/data/import");
  await userEvent.click(await screen.findByRole("button", { name: "Import now" }));
  await waitFor(() => {
    expect(sent).toContainEqual({
      method: "POST",
      path: "/imports",
      body: { cluster_id: "c-1" },
    });
  });
  unmount();

  renderApp("/data/history?cluster=c-1&status=rejected");
  await userEvent.click(await screen.findByRole("button", { name: "b-9" }));
  expect(await screen.findByText("checksum differs")).toBeInTheDocument();
  expect(screen.getByText("a.jsonl.gz, line 3: not valid JSON")).toBeInTheDocument();
  expect(sent.some(({ path }) => path.startsWith("/imports?cluster_id=c-1&status=rejected"))).toBe(
    true,
  );
});
