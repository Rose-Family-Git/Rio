import { expect, test, type Page, type Route } from "@playwright/test";
import { SKELETON_MAX_MS } from "../lib/skeleton.ts";

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada",
  role: "athlete",
  kind: "local",
  today: "2026-11-09",
  next_session: "2026-11-10",
  prefs: { easy_pace: "7:45", easy_pace_unit: "mi", intro_seen: true, no_watch: false },
};

const season = {
  today: "2026-11-09",
  inputs: {
    current_time: "2:02.9",
    start_date: "2026-04-19",
    goal_time: "1:55.0",
    goal_date: "2027-03-19",
  },
  plan: { sessions: [{ date: "2026-11-10" }] },
};

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function installApi(page: Page, signIn: (route: Route) => Promise<boolean>, holdSeasonMs = 0) {
  let signed = false;
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    if (path === "/auth/sign-in") {
      signed = await signIn(route);
      return;
    }
    if (path === "/auth/session" || path === "/auth/me") {
      if (!signed) return json(route, { signed_in: false });
      return json(route, { ...athlete, signed_in: true });
    }
    if (path === "/auth/availability") return json(route, { mode: "local" });
    if (path === "/seasons/current") {
      if (holdSeasonMs) await new Promise((resolve) => setTimeout(resolve, holdSeasonMs));
      return json(route, season);
    }
    if (path === "/home") {
      return json(route, {
        today: athlete.today,
        athlete,
        hello: "Hey, Ada",
        strava_offer: false,
        copy: "",
        season: {
          inputs: season.inputs,
          digest: "abc",
          view: { days_remaining: 130, phase: "4", mark: null, focus: "Speed endurance" },
          phase: null,
          pace_status: "No runs yet",
          next: null,
          upcoming: [],
          next_days: [],
          notes: [],
        },
      });
    }
    if (path === "/heart-rate") return json(route, { no_monitor: true, resting_hr: null, max_hr: null, zones: [] });
    return json(route, { detail: "Not mocked." }, 404);
  });
}

async function fillSignIn(page: Page) {
  await page.goto("/sign-in");
  await page.getByLabel("Email").fill("ada@example.com");
  await page.getByLabel("Password", { exact: true }).fill("wrong-password");
}

test("a wrong password shakes the card in red and stays on Log in", async ({ page }) => {
  await page.addInitScript(() => {
    localStorage.setItem("rio-theme", "light");
  });
  await installApi(page, async (route) => {
    await json(route, { detail: "Email or password does not match." }, 401);
    return false;
  });
  await fillSignIn(page);
  await page.getByRole("button", { name: "Log in" }).click();
  const card = page.locator(".rio-auth-card");
  await expect(card).toHaveClass(/is-mismatch/);
  await expect(card).toHaveClass(/is-shake/);
  await expect(page.getByText("Email or password does not match.")).toBeVisible();
  const color = await page.locator(".rio-auth-card .rio-error").evaluate((el) => getComputedStyle(el).color);
  expect(color).toBe("rgb(179, 38, 30)");
  const border = await card.evaluate((el) => getComputedStyle(el).borderTopColor);
  expect(border).toBe("rgb(179, 38, 30)");
  const animation = await card.evaluate((el) => getComputedStyle(el).animationName);
  expect(animation).toContain("rio-shake");
  await expect(page).toHaveURL(/\/sign-in$/);
  await expect(page.getByRole("button", { name: "Log in" })).toBeEnabled();
});

test("sign-in shows Signing in, then Opening your plan, and does not freeze", async ({ page }) => {
  await installApi(
    page,
    async (route) => {
      await new Promise((resolve) => setTimeout(resolve, 400));
      await json(route, { email: athlete.email, display_name: athlete.display_name, kind: "local" });
      return true;
    },
    700,
  );
  await fillSignIn(page);
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page.getByRole("button", { name: "Signing in" })).toBeVisible();
  await expect(page.getByText("Opening your plan")).toBeVisible();
  await expect(page).toHaveURL(/\/home$/);
  await expect(page.locator(".page-skeleton")).toHaveCount(0);
});

test("a hung sign-in ends on Try again", async ({ page }) => {
  test.setTimeout(20_000);
  await installApi(page, () => new Promise(() => false));
  await fillSignIn(page);
  const began = Date.now();
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page.getByRole("button", { name: "Signing in" })).toBeVisible();
  await expect(page.getByText("This page took too long to load.")).toBeVisible({ timeout: SKELETON_MAX_MS + 2_000 });
  expect(Date.now() - began).toBeLessThan(SKELETON_MAX_MS + 2_500);
  await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
  await expect(page).toHaveURL(/\/sign-in$/);
});

test("the first load of / is the splash, with no preloader", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Your Race, Your Plan, Your Result" })).toBeVisible();
  await expect(page.locator(".page-skeleton")).toHaveCount(0);
  await expect(page.locator(".rio-preloader")).toHaveCount(0);
  const display = await page.locator(".rio-opening-screen").evaluate((el) => getComputedStyle(el).display);
  expect(display).toBe("none");
});
