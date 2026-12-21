// Vite dev server + Vitest config for the Saakshya UI.
// The browser only ever talks to this server's origin; `/api` is proxied to the API container,
// so no CORS is needed. Target comes from VITE_API_PROXY_TARGET (set in docker-compose).
// VITE_USE_POLLING=1 switches file watching to polling if hot reload does not work through the
// Docker bind mount on a given machine (decided per machine by spike R2).
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// Read env without @types/node: the config runs in Node, where globalThis.process exists.
const env =
  (globalThis as unknown as { process?: { env: Record<string, string | undefined> } }).process
    ?.env ?? {};
const apiTarget = env.VITE_API_PROXY_TARGET ?? "http://127.0.0.1:8000";
const usePolling = env.VITE_USE_POLLING === "1";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "0.0.0.0",
    port: 5173,
    strictPort: true,
    proxy: {
      "/api": { target: apiTarget, changeOrigin: false },
    },
    watch: usePolling ? { usePolling: true, interval: 300 } : undefined,
  },
  test: {
    environment: "jsdom",
    include: ["src/**/*.test.{ts,tsx}"],
    setupFiles: ["src/test-setup.ts"],
    restoreMocks: true,
    // Without this vitest reads every CSS file as an empty string, so a test about styles.css would check nothing.
    css: true,
  },
});
