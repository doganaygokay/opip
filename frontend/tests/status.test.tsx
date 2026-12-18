import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { json, mockApi, ready, renderApp } from "./helpers";

describe("system status", () => {
  it("shows values reported by the backend", async () => {
    mockApi();
    renderApp();
    expect(await screen.findByText("System ready")).toBeInTheDocument();
    expect(screen.getByText("Version 9.8.7")).toBeInTheDocument();
    expect(screen.getByText("PostgreSQL 17.0, 1.5 ms")).toBeInTheDocument();
    expect(screen.getByText("Revision 0001")).toBeInTheDocument();
  });

  it("reads the body of a 503 to report a database outage", async () => {
    mockApi({
      "/ready": json(
        {
          status: "not_ready",
          database: { status: "unavailable", latency_ms: null, server_version: null },
          migrations: { status: "unknown", current_revision: null, expected_revision: "0001" },
        },
        503,
      ),
    });
    renderApp();
    expect(await screen.findByText("System problem")).toBeInTheDocument();
    expect(screen.getByText("The backend cannot connect to PostgreSQL")).toBeInTheDocument();
    expect(screen.getByText("Version 9.8.7")).toBeInTheDocument();
  });

  it("reports an outdated schema", async () => {
    mockApi({
      "/ready": json(
        {
          ...ready,
          status: "not_ready",
          migrations: { status: "out_of_date", current_revision: null, expected_revision: "0001" },
        },
        503,
      ),
    });
    renderApp();
    expect(await screen.findByText("Revision none, expected 0001")).toBeInTheDocument();
  });

  it("reports an unreachable backend", async () => {
    const badGateway = () =>
      Promise.resolve(
        new Response("<html>", { status: 502, headers: { "content-type": "text/html" } }),
      );
    mockApi({
      "/health": badGateway,
      "/ready": badGateway,
      "/metrics/summary": badGateway,
    });
    renderApp();
    expect(await screen.findByText("No response")).toBeInTheDocument();
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The OPIP backend is not reachable.",
    );
  });
});
