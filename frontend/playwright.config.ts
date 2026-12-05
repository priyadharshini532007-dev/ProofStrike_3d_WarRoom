// frontend/playwright.config.ts - browser tests in a real Chromium: keyboard-only use and WCAG checks (axe-core, colour
// contrast included, which jsdom cannot measure). Starts the real backend on a throwaway store and serves the production
// build (with its Content-Security-Policy) through `vite preview`.
// Run: npm run e2e   (first time: npx playwright install chromium)
import { defineConfig, devices } from "@playwright/test";

const API = 8011;
const WEB = 5174;

export default defineConfig({
  testDir: "e2e",
  outputDir: "e2e-results",                    // git-ignored; no screenshots or videos are kept
  timeout: 60_000,
  retries: 0,
  workers: 1,
  reporter: [["list"]],
  use: {
    baseURL: `http://127.0.0.1:${WEB}`,
    screenshot: "off",
    video: "off",
    trace: "off",
    reducedMotion: "reduce",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], viewport: { width: 1366, height: 820 } } }],
  webServer: [
    {
      command: "python e2e/serve_backend.py",
      url: `http://127.0.0.1:${API}/api/health`,
      env: { E2E_API_PORT: String(API) },
      reuseExistingServer: false,
      timeout: 120_000,
    },
    {
      // the production build, served with its Content-Security-Policy, so the tests also prove the CSP breaks nothing
      command: `npm run sync-assets && npm run build:validator && npx vite build --logLevel warn && npx vite preview --port ${WEB} --strictPort --host 127.0.0.1 --bypass-lock`,
      url: `http://127.0.0.1:${WEB}`,
      env: { PROOFSTRIKE_API: `http://127.0.0.1:${API}` },
      reuseExistingServer: false,
      timeout: 120_000,
    },
  ],
});
