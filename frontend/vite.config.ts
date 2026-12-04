// frontend/vite.config.ts - dev server proxies the backend (app/main.py on :8000), so the browser sees one origin.
/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const backend = process.env.PROOFSTRIKE_API ?? "http://127.0.0.1:8000";
const proxy = { target: backend, changeOrigin: true };

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    strictPort: true,
    fs: { allow: [".."] }, // contracts/*.json are imported from the repo root
    proxy: { "/api": proxy },
  },
  test: { environment: "node", include: ["src/**/*.test.ts"] },
});
