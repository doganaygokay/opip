import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { lines, NEW_ROLE, roleForm, roleInput, scopeText } from "../src/utils/access";
import type { Role } from "../src/types/api";
import { json, me, mockApi, renderApp } from "./helpers";

const permissions = [
  { area: "capacity", permissions: ["capacity.view"] },
  {
    area: "optimization",
    permissions: ["optimization.view", "optimization.run"],
  },
];
const admin: Role = {
  id: 1,
  name: "Administrator",
  description: "Every permission on all clusters and namespaces.",
  permissions: [],
  clusters: [],
  namespaces: [],
  groups: ["G_OPIP_Admins"],
  built_in: true,
  updated_at: "2026-01-01T00:00:00Z",
};

describe("login", () => {
  it("asks for a login and signs in", async () => {
    let signedIn = false;
    const sent = mockApi({
      "/auth/me": () =>
        signedIn ? json(me([], "ldap"))() : json({ detail: "Sign in to continue" }, 401)(),
      "POST /auth/login": () => {
        signedIn = true;
        return json(me([], "ldap"))();
      },
    });
    renderApp("/", { signedIn: null });
    await userEvent.type(await screen.findByLabelText("User name"), " ayse ");
    await userEvent.type(screen.getByLabelText("Password"), "secret");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(sent.find((item) => item.path === "/auth/login")?.body).toEqual({
      username: "ayse",
      password: "secret",
    });
    // Without any permission only the settings remain.
    expect(await screen.findByRole("heading", { level: 1, name: "Settings" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sign out" })).toBeInTheDocument();
  });

  it("shows a wrong password", async () => {
    mockApi({
      "/auth/me": json({ detail: "Sign in to continue" }, 401),
      "POST /auth/login": json({ detail: "Wrong user name or password" }, 401),
    });
    renderApp("/", { signedIn: null });
    await userEvent.type(await screen.findByLabelText("User name"), "ayse");
    await userEvent.type(screen.getByLabelText("Password"), "no");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Wrong user name or password");
  });
});

describe("login page", () => {
  it("names the organisation of the deployment and can show the password", async () => {
    mockApi({
      "/auth/me": json({ detail: "Sign in to continue" }, 401),
      "/auth/state": json({ login: "ldap", brand_name: "Example Air", brand_logo: true }),
    });
    renderApp("/", { signedIn: null });
    expect((await screen.findAllByText("Example Air"))[0]).toBeInTheDocument();
    expect(screen.getAllByRole("img", { name: "Example Air" })[0]).toHaveAttribute(
      "src",
      "/api/v1/auth/logo",
    );
    const password = screen.getByLabelText("Password");
    expect(password).toHaveAttribute("type", "password");
    await userEvent.click(screen.getByRole("button", { name: "Show the password" }));
    expect(password).toHaveAttribute("type", "text");
  });

  it("shows OPIP alone without an organisation", async () => {
    mockApi({ "/auth/me": json({ detail: "Sign in to continue" }, 401) });
    renderApp("/", { signedIn: null });
    expect(await screen.findByRole("heading", { name: "Sign in to OPIP" })).toBeVisible();
    expect(screen.queryByRole("img")).toBeNull();
  });
});

describe("permissions", () => {
  it("shows only the pages the roles allow", async () => {
    mockApi();
    renderApp("/", { signedIn: me(["optimization.view"]) });
    const menu = await screen.findByRole("navigation", { name: "Main" });
    const links = within(menu)
      .getAllByRole("link")
      .map((link) => link.textContent);
    expect(links).toEqual(["Resource optimization", "Settings"]);
  });

  it("explains a page outside the roles", async () => {
    mockApi();
    renderApp("/settings/access", { signedIn: me(["capacity.view"]) });
    expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent("No access");
  });
});

describe("access control", () => {
  it("creates a role from check boxes and groups", async () => {
    const sent = mockApi({
      "/auth/roles": json([admin]),
      "/auth/permissions": json(permissions),
      "POST /auth/roles": json({ ...admin, id: 2, built_in: false }, 201),
    });
    renderApp("/settings/access");
    await userEvent.click(await screen.findByRole("button", { name: "Add a role" }));
    await userEvent.type(screen.getByLabelText("Name"), "Shop owners");
    await userEvent.click(screen.getByRole("checkbox", { name: /View recommendations/ }));
    await userEvent.type(screen.getByLabelText("Namespaces"), "Shop-*{enter}shop-*");
    await userEvent.type(screen.getByLabelText("Directory groups"), "G_Shop{enter}G_Shop, G_Other");
    await userEvent.click(screen.getByRole("button", { name: "Save role" }));
    expect(
      sent.find((item) => item.method === "POST" && item.path === "/auth/roles")?.body,
    ).toEqual({
      name: "Shop owners",
      description: null,
      permissions: ["optimization.view"],
      clusters: [],
      namespaces: ["shop-*"],
      groups: ["G_Shop", "G_Other"],
    });
  });

  it("lets only the groups of the administrator role change", async () => {
    mockApi({
      "/auth/roles": json([admin]),
      "/auth/permissions": json(permissions),
    });
    renderApp("/settings/access");
    await userEvent.click(await screen.findByRole("button", { name: "Edit role Administrator" }));
    expect(screen.getByLabelText("Name")).toBeDisabled();
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Directory groups")).toHaveValue("G_OPIP_Admins");
  });
});

describe("role form", () => {
  it("turns text into lists and back", () => {
    expect(lines(" a \n\nb, a ")).toEqual(["a", "b"]);
    const role: Role = {
      ...admin,
      built_in: false,
      clusters: ["c-1"],
      namespaces: ["shop-*"],
      permissions: ["optimization.view"],
    };
    expect(roleInput(roleForm(role))).toEqual({
      name: "Administrator",
      description: "Every permission on all clusters and namespaces.",
      permissions: ["optimization.view"],
      clusters: ["c-1"],
      namespaces: ["shop-*"],
      groups: ["G_OPIP_Admins"],
    });
    expect(
      roleInput({
        ...NEW_ROLE,
        name: " x ",
        allClusters: true,
        clusters: ["c-1"],
      }).clusters,
    ).toEqual([]);
    expect(scopeText([], null)).toBe("All clusters; all namespaces");
    expect(scopeText(["a", "b"], ["shop-*"])).toBe("Clusters: a, b; namespaces shop-*");
  });
});
