import { defineConfig, devices } from "@playwright/test";

/** Coach and athlete flows with the public teams flag on. The default suite leaves it off. */
export default defineConfig({
  testDir: "./e2e",
  testMatch: "team.spec.ts",
  fullyParallel: false,
  retries: 0,
  use: { baseURL: "http://127.0.0.1:3016", storageState: "./e2e/analytics-declined.json" },
  webServer: {
    command: "npm run dev -- --hostname 127.0.0.1 --port 3016",
    url: "http://127.0.0.1:3016/sign-in",
    reuseExistingServer: !process.env.CI,
    timeout: 120_000,
    env: {
      NEXT_PUBLIC_RIO_API_URL: "http://127.0.0.1:8000",
      NEXT_PUBLIC_RIO_TEAMS_ENABLED: "true",
    },
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
