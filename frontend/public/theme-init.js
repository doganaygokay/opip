// Keep in sync with src/hooks/useTheme.ts
(function () {
  let theme = null;
  try {
    theme = localStorage.getItem("opip.theme");
  } catch {
    // Storage can be blocked; fall back to the system preference.
  }
  const dark =
    theme === "dark" || (theme !== "light" && matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
})();
