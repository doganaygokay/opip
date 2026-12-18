import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: true,
    port: 8080,
    strictPort: true,
    // File events do not cross Windows bind mounts into containers.
    watch: { usePolling: process.env.OPIP_DEV_POLLING === "true" },
    proxy: { "/api": process.env.OPIP_DEV_PROXY_TARGET ?? "http://localhost:8000" },
  },
  test: {
    environment: "jsdom",
    include: ["tests/**/*.test.{ts,tsx}"],
    setupFiles: ["tests/setup.ts"],
    // Other work on the computer can slow the tests down several times.
    testTimeout: 60_000,
    maxWorkers: "50%",
  },
});
