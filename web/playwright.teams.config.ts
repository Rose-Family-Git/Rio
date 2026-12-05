import { defineConfig, devices } from "@playwright/test";

const base = process.env.RIO_TEAMS_E2E_BASE || "http://127.0.0.1:3010";

export default defineConfig({
  testDir: "./e2e",
  testMatch: "team-join.spec.ts",
  fullyParallel: false,
  retries: 0,
  use: { baseURL: base },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
