import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// In development the browser talks to Vite (5173); /api is proxied to the FastAPI backend, so no CORS or secrets in the browser.
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { "/api": { target: process.env.VITE_BACKEND_URL ?? "http://127.0.0.1:8000", changeOrigin: false } } },
  test: { include: ["src/**/*.test.ts"], environment: "node" },
});
