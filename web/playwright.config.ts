import { defineConfig, devices } from "@playwright/test";
import { E2E_GA_ID } from "./e2e/analytics-id";

export default defineConfig({
  testDir: "./e2e",
  testIgnore: ["**/team-home-layout.spec.ts"],
  fullyParallel: true,
  retries: process.env.CI ? 1 : 0,
  // Decline is already stored so the banner does not cover clicks in the rest of the suite.
  // analytics.spec.ts clears that state for the consent cases.
  use: { baseURL: "http://localhost:3000", storageState: "./e2e/analytics-declined.json" },
  webServer: [
    {
      command: "python3 -m uvicorn api.main:app --host 127.0.0.1 --port 8000",
      cwd: "..",
      url: "http://127.0.0.1:8000/health",
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
      env: {
        RIO_SUPABASE_URL: "",
        RIO_SUPABASE_ANON_KEY: "",
        RIO_SUPABASE_SERVICE_ROLE_KEY: "",
        RIO_FRONTEND_ORIGIN: "http://localhost:3000",
        RIO_ACCOUNTS_PATH: "/tmp/rio-playwright-accounts.json",
        RIO_ADMIN_EMAIL: "admin@example.com",
        RIO_HERO_PATH: "/tmp/rio-playwright-hero.json",
        NEXT_PUBLIC_RIO_API_URL: "http://localhost:8000",
      },
    },
    {
      command: "npm run dev -- --hostname 127.0.0.1 --port 3000",
      url: "http://127.0.0.1:3000/sign-in",
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
      env: {
        NEXT_PUBLIC_RIO_API_URL: "http://localhost:8000",
        NEXT_PUBLIC_PASSWORD_RESET_ENABLED: "true",
        NEXT_PUBLIC_GA_ID: E2E_GA_ID,
      },
    },
    {
      command: "npm run dev -- --hostname 127.0.0.1 --port 3017",
      url: "http://127.0.0.1:3017/sign-in",
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
      env: {
        NEXT_PUBLIC_RIO_API_URL: "http://localhost:8000",
        NEXT_PUBLIC_PASSWORD_RESET_ENABLED: "true",
        NEXT_PUBLIC_RIO_TEAMS_ENABLED: "true",
        NEXT_PUBLIC_GA_ID: E2E_GA_ID,
        RIO_NEXT_DIST_DIR: ".next/coach-signup",
      },
    },
  ],
  projects: [
    {
      name: "chromium",
      testIgnore: ["**/team-home-layout.spec.ts", "**/coach-signup.spec.ts"],
      use: { ...devices["Desktop Chrome"] },
    },
    {
      name: "coach-signup",
      testMatch: "coach-signup.spec.ts",
      use: { ...devices["Desktop Chrome"], baseURL: "http://127.0.0.1:3017" },
    },
  ],
});
