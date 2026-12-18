import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { navigation } from "../src/layouts/navigation";
import { mockApi, renderApp } from "./helpers";

const items = navigation.flatMap((section) => section.items);

beforeEach(() => {
  mockApi();
});

describe("navigation", () => {
  it.each(items)("opens $label from the sidebar", async ({ label, planned }) => {
    renderApp("/nowhere");
    const menu = screen.getByRole("navigation", { name: "Main" });
    await userEvent.click(within(menu).getByRole("link", { name: new RegExp(`^${label}`) }));

    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(label);
    if (planned) {
      expect(screen.getByText(`Planned for phase ${String(planned.phase)}.`)).toBeInTheDocument();
    }
  });

  it("shows a not-found page for unknown addresses", () => {
    renderApp("/nowhere");
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Page not found");
  });

  it("collapses the sidebar, keeps links accessible and remembers the choice", async () => {
    const { unmount } = renderApp();
    await userEvent.click(screen.getByRole("button", { name: "Collapse sidebar" }));
    expect(screen.getByRole("link", { name: "Capacity forecast" })).toBeInTheDocument();
    unmount();
    renderApp();
    expect(screen.getByRole("button", { name: "Expand sidebar" })).toBeInTheDocument();
  });
});

it("switches theme from settings and from the header", async () => {
  renderApp("/settings");
  await userEvent.click(screen.getByRole("radio", { name: "Dark" }));
  expect(document.documentElement.dataset.theme).toBe("dark");
  await userEvent.click(screen.getByRole("button", { name: "Use light theme" }));
  expect(document.documentElement.dataset.theme).toBe("light");
  expect(screen.getByRole("radio", { name: "Light" })).toBeChecked();
});
