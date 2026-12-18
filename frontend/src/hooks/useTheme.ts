import { useSyncExternalStore } from "react";
import { storage } from "../utils/storage";

// Keep key and resolution rule in sync with public/theme-init.js
const KEY = "opip.theme";
export const THEMES = ["light", "dark", "system"] as const;
export type Theme = (typeof THEMES)[number];

const systemDark = () => matchMedia("(prefers-color-scheme: dark)");

function resolve(theme: Theme) {
  return { theme, dark: theme === "dark" || (theme === "system" && systemDark().matches) };
}

const stored = storage.get(KEY);
let current = resolve(stored === "light" || stored === "dark" ? stored : "system");
const listeners = new Set<() => void>();

function update(theme: Theme) {
  current = resolve(theme);
  document.documentElement.dataset.theme = current.dark ? "dark" : "light";
  listeners.forEach((notify) => {
    notify();
  });
}

export function setTheme(theme: Theme) {
  storage.set(KEY, theme);
  update(theme);
}

systemDark().addEventListener("change", () => {
  update(current.theme);
});

function subscribe(notify: () => void) {
  listeners.add(notify);
  return () => {
    listeners.delete(notify);
  };
}

/** The chosen preference, and whether it currently resolves to dark. */
export function useTheme() {
  return useSyncExternalStore(subscribe, () => current);
}
