import { defineConfig, devices } from "@playwright/test";

/** Team home with the public flag on. The default suite leaves the flag off. */
export default defineConfig({
  testDir: "./e2e",
  testMatch: "team-home-layout.spec.ts",
  fullyParallel: true,
  retries: 0,
  use: { baseURL: "http://127.0.0.1:3010" },
  webServer: {
    command: "npm run dev -- --hostname 127.0.0.1 --port 3010",
    url: "http://127.0.0.1:3010/sign-in",
    reuseExistingServer: !process.env.CI,
    timeout: 120_000,
    env: {
      NEXT_PUBLIC_RIO_API_URL: "http://127.0.0.1:8000",
      NEXT_PUBLIC_RIO_TEAMS_ENABLED: "true",
    },
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
