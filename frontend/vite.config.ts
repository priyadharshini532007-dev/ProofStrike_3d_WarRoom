// frontend/vite.config.ts - dev server proxies the backend (app/main.py on :8000), so the browser sees one origin.
/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { CSP } from "./src/csp.ts";

const backend = process.env.PROOFSTRIKE_API ?? "http://127.0.0.1:8000";
const proxy = { target: backend, changeOrigin: true };

export default defineConfig({
  plugins: [
    react(),
    {   // the built page carries its Content-Security-Policy (src/csp.ts); the dev server needs inline hot-reload code
      name: "proofstrike-csp",
      apply: "build",
      transformIndexHtml: () => [{ tag: "meta", attrs: { "http-equiv": "Content-Security-Policy", content: CSP }, injectTo: "head-prepend" }],
    },
  ],
  server: {
    port: 5173,
    strictPort: true,
    fs: { allow: [".."] }, // contracts/*.json are imported from the repo root
    proxy: { "/api": proxy },
  },
  build: {
    // vendor code in its own long-cached chunks; the 3D engine is fetched only when the 3D room or the game is shown
    rolldownOptions: {
      output: {
        codeSplitting: {
          groups: [
            { name: "vendor-motion", test: /node_modules[\/](framer-motion|motion-dom|motion-utils|gsap)/ },
            { name: "vendor-react", test: /node_modules[\/](react|react-dom|scheduler)[\/]/ },
            { name: "vendor-ajv", test: /node_modules[\/](ajv|ajv-formats|fast-deep-equal|fast-uri|json-schema-traverse)[\/]/ },
          ],
        },
      },
    },
  },
  test: {
    environment: "node",                        // component tests opt in with a "// @vitest-environment jsdom" line
    include: ["src/**/*.test.{ts,tsx}"],
    testTimeout: 30000,
    setupFiles: ["src/test/setup.ts"],
    coverage: {
      include: ["src/**/*.{ts,tsx}"],
      exclude: [
        "src/**/*.test.{ts,tsx}", "src/test/**", "src/events/types.ts",
        // WebGL scenes: need a GPU context that a test runner does not have; checked in the browser instead
        "src/three/WarRoom.tsx", "src/game/GameScene.tsx",
        // bootstrap shims: mount the app / host the planner in a Web Worker; their logic lives in tested modules
        "src/main.tsx", "src/game/planWorker.ts",
      ],
      // the build fails if line coverage drops below 98 %
      thresholds: { lines: 98 },
    },
  },
});
