import { expect, test, type Page, type Route } from "@playwright/test";
import { phaseLengthsLabel, seasonStartSundays, weekdayName } from "../lib/season-start";

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada",
  role: "athlete",
  kind: "local",
  today: "2026-11-10",
  next_session: null,
  prefs: {
    timezone: "America/Los_Angeles",
    pace_units: "mi",
    units: "miles",
    no_watch: false,
    easy_pace: "7:25",
    easy_pace_unit: "mi",
    intro_seen: true,
    date_format: "short",
    start_date: "today",
    confirm_adapt: false,
    show_ids: false,
    compact: false,
    preferred: "",
  },
};

const saved = {
  today: "2026-11-10",
  inputs: {
    current_time: "2:05.0",
    start_date: "2026-04-19",
    goal_time: "1:55.0",
    goal_date: "2027-03-19",
  },
  plan: { sessions: [] },
};

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function install(page: Page, season: unknown) {
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    if (path === "/auth/me") return json(route, athlete);
    if (path === "/auth/google") return json(route, { detail: "Accounts are not available." }, 503);
    if (path === "/seasons/current") return json(route, season);
    if (path === "/home") {
      return json(route, {
        today: athlete.today,
        athlete,
        hello: "Hey, Ada",
        strava_offer: false,
        copy: "",
        season: { inputs: saved.inputs, view: { days_remaining: 100, phase: "1", mark: null, focus: "Aerobic" }, next: null, next_days: [], notes: [] },
      });
    }
    return json(route, { detail: "Not mocked." }, 404);
  });
}

test("a race date shows three Sunday starts for 24, 16, and 8 weeks", async ({ page }) => {
  await install(page, null);
  for (const race of ["2027-03-20", "2027-03-21", "2026-06-07", "2024-02-29"]) {
    await page.goto(`/when-to-start?race=${race}`);
    await expect(page.getByRole("heading", { name: "When to start your 800 season", exact: true })).toBeVisible();
    await expect(page.getByLabel("Race date")).toHaveValue(race);
    const options = seasonStartSundays(race);
    for (const option of options) {
      const card = page.locator(`article[data-weeks="${option.weeks}"]`);
      await expect(card).toHaveAttribute("data-reason", "season_start_sunday");
      await expect(card.getByRole("heading", { name: `${option.weeks}-week season` })).toBeVisible();
      await expect(card.getByText(phaseLengthsLabel(option.phaseLengths))).toBeVisible();
      await expect(card.locator("time")).toContainText(weekdayName(option.startDate));
      await expect(card.getByRole("link", { name: `Use this ${option.weeks}-week start` })).toHaveAttribute(
        "href",
        `/start?start_date=${option.startDate}&goal_date=${option.goalDate}`,
      );
    }
  }
});

test("changing the race date moves the three Sundays", async ({ page }) => {
  await install(page, null);
  await page.goto("/when-to-start?race=2027-03-20");
  const before = seasonStartSundays("2027-03-20")[0].startDate;
  await expect(page.locator('article[data-weeks="24"] time')).toContainText("Oct 4, 2026");
  await page.getByLabel("Race date").fill("2027-07-04");
  const after = seasonStartSundays("2027-07-04")[0].startDate;
  expect(after).not.toBe(before);
  await expect(page.locator('article[data-weeks="24"] time')).toContainText("Jan 24, 2027");
  await expect(page.locator('article[data-weeks="8"] time')).toContainText("May 16, 2027");
});

test("a saved race opens the page, and the chosen Sunday stays on Start", async ({ page }) => {
  await install(page, saved);
  await page.goto("/when-to-start");
  await expect(page.getByLabel("Race date")).toHaveValue("2027-03-19");
  const option = seasonStartSundays("2027-03-19").find((item) => item.weeks === 16);
  if (!option) throw new Error("missing 16-week start");
  await page.getByRole("link", { name: "Use this 16-week start" }).click();
  await expect(page).toHaveURL(new RegExp(`start_date=${option.startDate}`));
  await expect(page.getByRole("heading", { name: "Start", exact: true })).toBeVisible();
  await expect(page.getByRole("textbox", { name: "Start date" })).toHaveValue(option.startDate);
  await expect(page.getByRole("textbox", { name: "Goal date" })).toHaveValue("2027-03-19");
  await expect(page.getByRole("link", { name: "When to start your 800 season" })).toHaveAttribute(
    "href",
    "/when-to-start?race=2027-03-19",
  );
});

test("More lists the page, and a bad race date does not invent Sundays", async ({ page }) => {
  await install(page, null);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/more");
  await page.locator(".rio-more-list").getByRole("link", { name: /When to start/ }).click();
  await expect(page.getByRole("heading", { name: "When to start your 800 season" })).toBeVisible();
  await expect(page.getByText("Enter the day of the race.")).toBeVisible();
  const box = await page.evaluate(() => ({
    scroll: document.documentElement.scrollWidth,
    client: document.documentElement.clientWidth,
  }));
  expect(box.scroll).toBeLessThanOrEqual(box.client + 1);
  await page.goto("/when-to-start?race=2023-02-29");
  await expect(page.getByText("That is not a calendar date.")).toBeVisible();
  await expect(page.getByRole("heading", { name: "24-week season" })).toHaveCount(0);
  await page.goto("/when-to-start?race=0001-01-01");
  await expect(page.getByText("That race is too early for these seasons.")).toBeVisible();
  await expect(page.getByRole("heading", { name: "24-week season" })).toHaveCount(0);
});
