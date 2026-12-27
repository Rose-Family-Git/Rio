import { mkdirSync } from "node:fs";
import { expect, test, type Page, type Route } from "@playwright/test";

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada",
  role: "athlete",
  kind: "local",
  today: "2026-11-10",
  next_session: "2026-11-10",
  prefs: {
    easy_pace: "7:45",
    easy_pace_unit: "mi",
    intro_seen: true,
    no_watch: false,
    units: "miles",
    pace_units: "mi",
    show_ids: false,
    compact: false,
  },
};

const families = [
  { id: "aerobic", label: "Aerobic" },
  { id: "aerobic_power", label: "Aerobic power" },
  { id: "anaerobic_capacity", label: "Anaerobic" },
  { id: "max_velocity", label: "Max velocity" },
  { id: "race_readiness", label: "Race readiness" },
  { id: "speed", label: "Speed" },
  { id: "speed_endurance", label: "Speed endurance" },
  { id: "threshold", label: "Threshold" },
];

const workouts = [
  {
    id: "aer_10000_r0_x1",
    description: "Easy 50–60 min, about 6.2 mi",
    capacity: "Aerobic",
    family: "aerobic",
    phases: [1, 2, 3, 4, 5, 6, 7, 8],
  },
  {
    id: "aer_12000_r0_x1",
    description: "Long easy, about 7.5 mi",
    capacity: "Aerobic",
    family: "aerobic",
    phases: [1, 2, 3, 4, 5, 6, 7],
  },
  {
    id: "rr_800_r0_x1",
    description: "800 m race",
    capacity: "Race readiness",
    family: "race_readiness",
    phases: [8],
  },
  {
    id: "se_400_r90_x6",
    description: "6 × 400 m, 90 s rest",
    capacity: "Speed endurance",
    family: "speed_endurance",
    phases: [4],
  },
];

function menu(rows = workouts) {
  return { count: rows.length, workouts: rows, families };
}

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function install(page: Page, options: { showIds?: boolean; fail?: string; hold?: Promise<void> } = {}) {
  const person = { ...athlete, prefs: { ...athlete.prefs, show_ids: options.showIds === true } };
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    if (path === "/auth/me") return json(route, person);
    if (path === "/auth/google") return json(route, { detail: "Accounts are not available." }, 503);
    if (path === "/library") {
      if (options.hold) await options.hold;
      if (options.fail) return json(route, { detail: options.fail }, 500);
      const q = url.searchParams.get("q") || "";
      const family = url.searchParams.get("family") || "";
      const phase = url.searchParams.get("phase");
      let rows = workouts;
      if (family) rows = rows.filter((row) => row.family === family);
      if (phase) rows = rows.filter((row) => row.phases.includes(Number(phase)));
      if (q) {
        const needle = q.toLowerCase();
        rows = rows.filter((row) => `${row.description} ${row.id} ${row.capacity}`.toLowerCase().includes(needle));
      }
      return json(route, menu(rows));
    }
    if (path.startsWith("/library/")) {
      const id = decodeURIComponent(path.slice("/library/".length));
      const row = workouts.find((item) => item.id === id);
      if (!row) return json(route, { detail: "That workout is not on the menu." }, 404);
      const steps = id.includes("_up_") ? ["40 m", "60 m", "80 m", "120 m"] : null;
      return json(route, {
        id,
        name: row.description,
        description: row.description,
        sets_and_reps: row.description,
        steps,
        purpose: row.family === "aerobic" ? "recover" : row.family === "race_readiness" ? "sharpen" : "build",
        pace: row.family === "aerobic" ? "Easy" : "Near goal 800",
      });
    }
    return json(route, { detail: "Not mocked." }, 404);
  });
}

test("a slow menu shows the nav and a skeleton", async ({ page }) => {
  const shots = process.env.RIO_ARTIFACTS || "test-results";
  mkdirSync(shots, { recursive: true });
  let release: () => void = () => undefined;
  const hold = new Promise<void>((resolve) => {
    release = resolve;
  });
  await install(page, { hold });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/library");
  await expect(page.getByRole("navigation", { name: "Pages" }).getByRole("link", { name: "Home" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Plan" })).toBeVisible();
  await expect(page.getByText("Loading", { exact: true })).toHaveCount(0);
  await expect(page.locator(".rio-skel").first()).toBeVisible();
  await page.screenshot({ path: `${shots}/library-skeleton-phone.png`, fullPage: true });
  release();
  await expect(page.getByText("4 workouts")).toBeVisible();
  await expect(page.locator(".rio-skel")).toHaveCount(0);
});

test("the menu, a search, an empty result, and a load error", async ({ page }) => {
  await install(page);
  await page.goto("/library");
  await expect(page.getByRole("heading", { name: "Library" })).toBeVisible();
  await expect(page.getByText("SYNTHETIC")).toHaveCount(0);
  await expect(page.getByText("DEMO")).toHaveCount(0);
  await expect(page.locator("img")).toHaveCount(0);
  await expect(page.getByLabel("Search")).toHaveAttribute("placeholder", "Search workouts");
  await expect(page.getByText("The quality that workout builds, such as speed or endurance.")).toBeHidden();
  const help = await page.getByRole("button", { name: "What it trains: help" }).boundingBox();
  expect(Math.round(help?.width || 0)).toBeGreaterThanOrEqual(44);
  expect(Math.round(help?.height || 0)).toBeGreaterThanOrEqual(44);
  await page.getByRole("button", { name: "What it trains: help" }).hover();
  await expect(page.getByText("The quality that workout builds, such as speed or endurance.")).toBeVisible();
  await page.getByRole("button", { name: "Phase: help" }).focus();
  await expect(page.getByText("A phase is a training block. The season moves through eight of them.")).toBeVisible();
  await expect(page.locator("#library-capacity")).toContainText("Aerobic power");
  await expect(page.locator("#library-phase")).toContainText("Phase 8");
  await expect(page.getByText("4 workouts")).toBeVisible();
  const mobility = page.locator(".rio-lib-mobility");
  await expect(mobility.getByRole("heading", { name: "Mobility & recovery" })).toBeVisible();
  await expect(mobility.getByRole("link", { name: "Stretch" })).toHaveAttribute("href", "/stretch");
  await expect(mobility.getByRole("link", { name: "Recovery" })).toHaveAttribute("href", "/recovery");
  await expect(mobility.getByRole("link", { name: "Core" })).toHaveAttribute("href", "/core");
  await expect(mobility.getByRole("link", { name: "Foam" })).toHaveAttribute("href", "/foam");
  await expect(page.locator("#lib-aerobic")).toBeVisible();
  await expect(page.getByText("Easy 50–60 min, about 6.2 mi")).toBeHidden();
  await page.locator("#lib-aerobic summary").click();
  await expect(page.getByText("Easy 50–60 min, about 6.2 mi")).toBeVisible();
  await page.locator("#lib-race-readiness summary").click();
  await expect(page.getByText("800 m race")).toBeVisible();
  await expect(page.getByText("aer_10000_r0_x1")).toHaveCount(0);
  await expect(page.locator(".rio-lib-row a")).toHaveCount(0);
  const background = await page.locator(".page-library").evaluate((el) => getComputedStyle(el).backgroundImage);
  expect(background).toBe("none");

  await page.getByLabel("Search").fill("rr_800");
  await expect(page.getByText("1 workout")).toBeVisible();
  await expect(page.getByText("800 m race")).toBeVisible();
  await expect(page.getByText("6 × 400 m, 90 s rest")).toHaveCount(0);

  await page.getByLabel("Search").fill("no-such-workout");
  await expect(page.getByText("No workouts.")).toBeVisible();
  await expect(page.getByText("0 workouts")).toBeVisible();

  await page.getByLabel("Search").fill("");
  await page.locator("#library-capacity").selectOption("speed_endurance");
  await expect(page.getByText("1 workout")).toBeVisible();
  await expect(page.getByText("6 × 400 m, 90 s rest")).toBeVisible();
  await page.locator("#library-capacity").selectOption("All");
  await page.locator("#library-phase").selectOption("8");
  await page.locator("#lib-race-readiness summary").click();
  await expect(page.getByText("800 m race")).toBeVisible();
  await expect(page.getByText("Long easy, about 7.5 mi")).toHaveCount(0);
});

test("a failed menu is the exception sentence, not an empty list", async ({ page }) => {
  await install(page, { fail: "menu <broken>" });
  await page.goto("/library");
  await expect(page.getByText("menu <broken>")).toBeVisible();
  await expect(page.locator(".rio-error b")).toHaveCount(0);
  await expect(page.getByText("No workouts.")).toHaveCount(0);
  await expect(page.locator(".rio-lib-row")).toHaveCount(0);
});

test("template ids show only when the setting is on", async ({ page }) => {
  await install(page, { showIds: true });
  await page.goto("/library");
  await page.locator("#lib-aerobic summary").click();
  await expect(page.getByText("aer_10000_r0_x1")).toBeVisible();
  await page.locator("#lib-race-readiness summary").click();
  await expect(page.getByText("rr_800_r0_x1")).toBeVisible();
});

test("a focus card opens over the library and closes every way", async ({ page }) => {
  await install(page);
  await page.goto("/library");
  await page.locator("#lib-speed-endurance summary").click();
  await page.getByRole("button", { name: /6 × 400 m, 90 s rest/ }).click();
  const dialog = page.getByTestId("library-focus");
  await expect(dialog).toBeVisible();
  await expect(dialog.getByRole("heading", { name: "6 × 400 m, 90 s rest" })).toBeVisible();
  await expect(dialog.getByText("Sets and reps")).toBeVisible();
  await expect(dialog.getByText("Purpose")).toBeVisible();
  await expect(dialog.getByText("Pace")).toBeVisible();
  await expect(dialog.getByText("Add to today")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Previous workout" })).toHaveAttribute("aria-disabled", "false");
  await expect(page.getByRole("button", { name: "Next workout" })).toHaveAttribute("aria-disabled", "true");
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await page.locator("#lib-aerobic summary").click();
  await page.getByRole("button", { name: /Easy 50–60 min/ }).click();
  await expect(page.getByRole("button", { name: "Previous workout" })).toHaveAttribute("aria-disabled", "true");
  await page.getByTestId("library-focus").getByRole("button", { name: "Close" }).click();
  await expect(page.getByTestId("library-focus")).toHaveCount(0);
  await page.locator("#lib-race-readiness summary").click();
  await page.getByRole("button", { name: /800 m race/ }).click();
  await page.locator(".rio-lib-focus-backdrop").click({ position: { x: 8, y: 8 }, force: true });
  await expect(page.getByTestId("library-focus")).toHaveCount(0);
  if (!(await page.getByRole("button", { name: /6 × 400 m, 90 s rest/ }).isVisible())) {
    await page.locator("#lib-speed-endurance summary").click();
  }
  await page.getByRole("button", { name: /6 × 400 m, 90 s rest/ }).click();
  await expect(page.getByTestId("library-focus")).toBeVisible();
  await page.goBack();
  await expect(page.getByTestId("library-focus")).toHaveCount(0);
});

test("the first library paint shows one page and Show more reveals the rest", async ({ page }) => {
  const many = Array.from({ length: 21 }, (_, index) => ({
    id: `aer_${4000 + index * 100}_r0_x1`,
    description: `Easy page row ${index + 1}`,
    capacity: "Aerobic",
    family: "aerobic",
    phases: [1, 2, 3, 4, 5, 6, 7, 8],
  }));
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    if (url.pathname === "/auth/me") {
      await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(athlete) });
      return;
    }
    if (url.pathname === "/library") {
      const family = url.searchParams.get("family") || "";
      const rows = family ? many.filter((row) => row.family === family) : many;
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ count: rows.length, workouts: rows, families }),
      });
      return;
    }
    await route.fulfill({ status: 404, contentType: "application/json", body: JSON.stringify({ detail: "Not mocked." }) });
  });
  await page.goto("/library");
  await expect(page.getByText("21 workouts")).toBeVisible();
  await expect(page.locator("#lib-aerobic")).toBeVisible();
  await expect(page.locator(".rio-lib-row")).toHaveCount(20);
  await expect(page.getByText("Easy page row 1", { exact: true })).toBeVisible();
  await expect(page.getByText("Easy page row 21", { exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "Show more" }).click();
  await expect(page.locator(".rio-lib-row")).toHaveCount(21);
  await expect(page.getByText("Easy page row 21", { exact: true })).toBeVisible();
  await expect(page.locator("#lib-aerobic")).toHaveCount(1);
  await page.locator("#library-capacity").selectOption("aerobic");
  await expect(page.getByText("21 workouts")).toBeVisible();
  await expect(page.locator(".rio-lib-row")).toHaveCount(20);
});

test("More still lists its pages under the nav", async ({ page }) => {
  await install(page);
  await page.goto("/more");
  const sub = page.getByRole("navigation", { name: "More" });
  await expect(sub.getByRole("link", { name: "Past seasons" })).toHaveAttribute("href", "/past-seasons");
  await expect(sub.getByRole("link", { name: "Profile" })).toHaveAttribute("href", "/profile");
  await expect(sub.getByRole("link", { name: "Settings" })).toHaveAttribute("href", "/settings");
  await expect(sub.getByRole("link", { name: "Guide" })).toHaveAttribute("href", "/guide");
  await expect(sub.getByRole("link", { name: "About" })).toHaveAttribute("href", "/about");
  await expect(sub.getByRole("link", { name: "Creators" })).toHaveAttribute("href", "/creators");
  await page.goto("/library");
  await expect(page.getByRole("navigation", { name: "More" })).toHaveCount(0);
  await expect(page.getByRole("navigation", { name: "Library" }).getByRole("link", { name: "Library" })).toHaveAttribute("aria-current", "page");
});
