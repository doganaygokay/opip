import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import ts from "typescript";
import { afterEach, describe, expect, it, vi } from "vitest";
import { language, locale, matcher, setLanguage, t, tm } from "../src/i18n";
import { MESSAGES } from "../src/i18n/messages.tr";
import { TURKISH } from "../src/i18n/tr";
import { json, mockApi } from "./helpers";

const SOURCES = import.meta.glob<string>("../src/**/*.{ts,tsx}", {
  query: "?raw",
  import: "default",
  eager: true,
});

/** The literal keys of t() and plural(), and text that is written into the page without them. */
function readSource(name: string, source: string) {
  const keys: string[] = [];
  const loose: string[] = [];
  const visit = (node: ts.Node) => {
    if (ts.isCallExpression(node) && ts.isIdentifier(node.expression)) {
      const { text } = node.expression;
      const used = text === "t" ? [0] : text === "plural" ? [1, 2] : [];
      for (const index of used) {
        const key = node.arguments[index];
        if (key && ts.isStringLiteralLike(key)) keys.push(key.text);
        else if (!name.includes("/i18n/")) loose.push(`${name}: ${node.getText()}`);
      }
    }
    if (ts.isJsxText(node) && /\p{L}{2}/u.test(node.text) && node.text.trim() !== "OPIP") {
      loose.push(`${name}: ${node.text.trim()}`);
    }
    ts.forEachChild(node, visit);
  };
  const kind = name.endsWith("x") ? ts.ScriptKind.TSX : ts.ScriptKind.TS;
  visit(ts.createSourceFile(name, source, ts.ScriptTarget.Latest, true, kind));
  return { keys, loose };
}

const read = Object.entries(SOURCES).map(([name, source]) => readSource(name, source));
const keys = new Set(read.flatMap((file) => file.keys));
const gaps = (text: string) => [...new Set(text.match(/\{\w+(:number)?\}/g))].sort();

describe("translations", () => {
  it("covers every text of the interface", () => {
    expect(keys.size).toBeGreaterThan(500);
    expect(read.flatMap(({ loose }) => loose)).toEqual([]);
    expect([...keys].filter((key) => !(key in TURKISH))).toEqual([]);
    expect(Object.keys(TURKISH).filter((key) => !keys.has(key))).toEqual([]);
  });

  it("keeps every value and link", () => {
    for (const [english, turkish] of Object.entries(TURKISH)) {
      expect(gaps(turkish), english).toEqual(gaps(english));
      expect(turkish.split(/<\/?a>/).length, english).toBe(english.split(/<\/?a>/).length);
    }
    for (const [english, turkish] of Object.entries(MESSAGES)) {
      const count = english.split("{}").length - 1;
      for (const gap of gaps(turkish)) expect(Number(gap[1]), english).toBeLessThanOrEqual(count);
    }
  });

  it("recognises messages of the backend by their text", () => {
    const translate = matcher(MESSAGES);
    expect(translate("Importing nonprod-01, batch 2 of 9")).toBe(
      "nonprod-01 içe aktarılıyor, batch 2 / 9",
    );
    expect(
      translate("No other model was clearly better than this baseline in 1 test 7 days ahead."),
    ).toMatch(/^7 günlük tahminlerle yapılan 1 testte/);
    // A message inside another one.
    expect(translate("No forecast of pods. There are no measurements in the last 24 hours.")).toBe(
      "pods için tahmin yok. Son 24 saatte ölçüm yok.",
    );
    expect(translate("Something new")).toBeUndefined();
  });
});

describe("language", () => {
  afterEach(() => {
    vi.resetModules();
  });

  it("is English here, with the text of the code", () => {
    expect([language, locale]).toEqual(["en", "en-GB"]);
    expect(t("Delete {name}", { name: "A" })).toBe("Delete A");
    expect(tm("This cluster has no data")).toBe("This cluster has no data");
  });

  it("is chosen in the header and remembered", async () => {
    mockApi();
    const { renderApp } = await import("./helpers");
    renderApp("/settings");
    const choice = screen.getByRole("group", { name: "Language" });
    expect(within(choice).getByRole("button", { name: "English" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    setLanguage("en"); // the present one: nothing to load again
    expect(localStorage.getItem("opip.language")).toBeNull();
    // jsdom cannot load a page again, and says so.
    const complaint = vi.spyOn(console, "error").mockImplementation(() => undefined);
    await userEvent.click(within(choice).getByRole("button", { name: "Türkçe" }));
    complaint.mockRestore();
    expect(localStorage.getItem("opip.language")).toBe("tr");
  });

  it("shows pages, numbers and errors in Turkish", async () => {
    localStorage.setItem("opip.language", "tr");
    vi.resetModules();
    const helpers = await import("./helpers");
    mockApi({
      "/metrics/summary": json([helpers.summary]),
      "/data-quality": json({ detail: "Cluster x-1 does not exist" }, 404),
    });
    const { unmount } = helpers.renderApp();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Genel bakış");
    expect(document.documentElement.lang).toBe("tr");
    expect(await screen.findAllByText("SENTETİK")).not.toHaveLength(0);
    expect(screen.getByText("%90")).toBeInTheDocument();
    unmount();

    helpers.renderApp("/data/quality");
    expect(await screen.findByText("x-1 cluster'ı bulunamadı")).toBeInTheDocument();

    const { formatBytes, formatCount } = await import("../src/utils/format");
    expect([formatCount(12_345), formatBytes(1.5 * 1024 ** 3)]).toEqual(["12.345", "1,5 GiB"]);
    const { tm: translated } = await import("../src/i18n");
    expect(
      translated(
        "In 12 tests on past data the 80% interval contained only 65% of the measurements, so it was made 1.4 times as wide.",
      ),
    ).toMatch(/%65 kadarını içerdi; bu yüzden aralık 1,4 katına genişletildi\.$/);
  });

  it("takes a decimal comma", async () => {
    const { parseNumber } = await import("../src/utils/forms");
    expect([parseNumber("1,5"), parseNumber(" -0.5 "), parseNumber(",5")]).toEqual([
      1.5, -0.5, 0.5,
    ]);
    expect(parseNumber("1,234,567")).toBeNaN();
  });
});
