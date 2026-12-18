import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { dataset, job, json, mockApi, renderApp } from "./helpers";

const open = async () => {
  renderApp("/synthetic");
  await screen.findByLabelText("Scenario");
};

describe("synthetic data", () => {
  it("generates the configured dataset", async () => {
    const sent = mockApi({
      "POST /synthetic/generate": json({ dataset_uid: "d-1", job }, 202),
    });
    await open();
    expect(await screen.findByText(/About 1,000 records and 2 GiB/)).toBeInTheDocument();

    const days = screen.getByLabelText("Days of history");
    await userEvent.clear(days);
    await userEvent.type(days, "90");
    // 280 + 90 * 1.2 of 480 cores; 950 + 90 * 4 of 1920 GiB; 1500 + 90 * 5 of 2000 pods
    expect(
      screen.getByText(/90 days.* 80.8% of CPU, 68.2% of memory and 97.5% of pod capacity/),
    ).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Scenario"), "Stable");
    expect(screen.getByText("About Stable")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Add another cluster" }));
    await userEvent.click(screen.getByRole("button", { name: "Generate dataset" }));

    await waitFor(() => {
      expect(sent.some(({ path }) => path === "/synthetic/generate")).toBe(true);
    });
    const { body } = sent.find(({ path }) => path === "/synthetic/generate") ?? {};
    // The scenario changes the behavior and keeps the chosen length; no end means "now".
    expect(body).toMatchObject({
      scenario: "stable",
      noise: 0.1,
      days: 90,
      end_at: null,
      clusters: [{ cluster_id: "nonprod-01" }, { cluster_id: "nonprod-02" }],
    });
  });

  it.each(["13", "366", "20.5"])("refuses a history of %s days", async (value) => {
    const sent = mockApi();
    await open();
    const days = screen.getByLabelText("Days of history");
    await userEvent.clear(days);
    await userEvent.type(days, value);
    await userEvent.click(screen.getByRole("button", { name: "Generate dataset" }));
    await waitFor(() => {
      expect(days).toBeInvalid();
    });
    expect(sent.some(({ path }) => path === "/synthetic/generate")).toBe(false);
  });

  it("warns when the dataset is too large", async () => {
    mockApi({
      "POST /synthetic/estimate": json({ records: 9000, database_bytes: 1, max_records: 5000 }),
    });
    await open();
    expect(await screen.findByText(/The limit is 5,000/)).toBeInTheDocument();
  });

  it("shows progress and cancels a run", async () => {
    const sent = mockApi({
      "/jobs": json([job]),
      "/synthetic/datasets": json([{ ...dataset, job }]),
      "POST /jobs/j-1/cancel": json({ ...job, cancel_requested: true }),
    });
    await open();
    expect(await screen.findByRole("progressbar")).toHaveAttribute("aria-valuenow", "42");
    expect(screen.getByText("Importing c-1, batch 1 of 2")).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Delete First" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(sent.some(({ path }) => path === "/jobs/j-1/cancel")).toBe(true);
  });

  it("deletes a dataset only after confirmation", async () => {
    const sent = mockApi({
      "/synthetic/datasets": json([dataset]),
      "DELETE /synthetic/datasets/d-1": json(job, 202),
    });
    await open();
    const deleted = () => sent.some(({ method }) => method === "DELETE");
    await userEvent.click(await screen.findByRole("button", { name: "Delete First" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Keep" }));
    expect(deleted()).toBe(false);
    await userEvent.click(screen.getByRole("button", { name: "Delete First" }));
    await userEvent.click(screen.getByRole("button", { name: "Delete dataset" }));
    expect(deleted()).toBe(true);
  });

  it("fills the form with the settings of an earlier dataset", async () => {
    mockApi({ "/synthetic/datasets": json([dataset]) });
    await open();
    expect(await screen.findByText("1,234")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Use settings of First" }));
    expect(screen.getByLabelText("Seed")).toHaveValue(7);
    expect(screen.getByLabelText("End of history (UTC)")).toHaveValue("2026-01-01T00:00");
  });
});
