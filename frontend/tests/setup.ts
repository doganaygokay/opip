import "@testing-library/jest-dom/vitest";
import { cleanup, configure } from "@testing-library/react";
import { afterEach, vi } from "vitest";

// The default of one second is too short on a busy computer.
configure({ asyncUtilTimeout: 15_000 });

// jsdom has no matchMedia.
vi.stubGlobal("matchMedia", (query: string) => ({
  matches: false,
  media: query,
  addEventListener: () => undefined,
  removeEventListener: () => undefined,
}));

// Nor can it open dialogs or scroll.
HTMLDialogElement.prototype.showModal = function showModal() {
  this.open = true;
};
Element.prototype.scrollIntoView = () => undefined;
vi.stubGlobal("scrollTo", () => undefined);

afterEach(() => {
  cleanup();
  localStorage.clear();
});
