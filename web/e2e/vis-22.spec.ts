import { expect, test, type Page, type Route } from "@playwright/test";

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

const families = [
  { id: "aerobic", label: "Aerobic" },
  { id: "speed_endurance", label: "Speed endurance" },
];

const workouts = [
  {
    id: "aer_10000_r0_x1",
    description: "Easy 50–60 min, about 6.2 mi",
    capacity: "Aerobic",
    family: "aerobic",
    phases: [1],
  },
  {
    id: "se_400_r90_x6",
    description: "6 × 400 m, 90 s rest",
    capacity: "Speed endurance",
    family: "speed_endurance",
    phases: [4],
  },
];

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function install(page: Page, options: { holdHeart?: Promise<void> } = {}) {
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    if (path === "/auth/me" || path === "/auth/session") return json(route, athlete);
    if (path === "/seasons/past") {
      return json(route, {
        today: "2026-11-10",
        seasons: [
          {
            inputs: {
              current_time: "2:08.00",
              start_date: "2019-03-02",
              goal_time: "1:59.00",
              goal_date: "2019-06-01",
            },
            stats: [
              { label: "Season", value: "Mar 2, 2019 – Jun 1, 2019" },
              { label: "Goal time", value: "1:59.00" },
            ],
          },
        ],
        open: [],
      });
    }
    if (path === "/library") return json(route, { count: workouts.length, workouts, families });
    if (path === "/heart-rate") {
      if (options.holdHeart) await options.holdHeart;
      return json(route, {
        no_monitor: false,
        resting_hr: null,
        max_hr: null,
        zones: [],
        custom: false,
      });
    }
    if (path === "/seasons/current") return json(route, null);
    return json(route, { detail: "Not mocked." }, 404);
  });
}

test("SV5 a past season shows the goal time as minutes:seconds.tenths", async ({ page }) => {
  await install(page);
  await page.goto("/past-seasons");
  await expect(page.getByText("1:59.0", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("1:59.00")).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Open plan, Mar 2, 2019 Jun 1, 2019 1:59.0" })).toBeVisible();
});

test("SV6 the heart-rate sentence is on the page before the form loads", async ({ page }) => {
  let release: () => void = () => undefined;
  const holdHeart = new Promise<void>((resolve) => {
    release = resolve;
  });
  await install(page, { holdHeart });
  await page.goto("/heart-rate");
  await expect(
    page.getByText(
      "Resting and max heart rate set five Karvonen zones. Skip this if you have no monitor, and RIO keeps using your easy pace.",
    ),
  ).toBeVisible();
  await expect(page.locator("#resting-hr")).toHaveCount(0);
  release();
  await expect(page.getByText("Zones use the Karvonen (heart rate reserve) method.")).toBeVisible();
});

test("SV7 the active tab is current on the wide nav", async ({ page }) => {
  await install(page);
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto("/library");
  const tab = page.getByRole("navigation", { name: "Pages" }).getByRole("link", { name: "Library", exact: true });
  await expect(tab).toHaveAttribute("aria-current", "page");
  const marked = await tab.evaluate((node) => {
    const shadow = getComputedStyle(node).boxShadow;
    const bar = node.parentElement?.querySelector(".rio-nav-indicator");
    const width = bar instanceof HTMLElement ? bar.getBoundingClientRect().width : 0;
    return shadow !== "none" || width > 0;
  });
  expect(marked).toBe(true);
});

test("SV8 the Creators eyebrow is 16px white on a phone", async ({ page }) => {
  await install(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/creators");
  const eyebrow = page.locator(".page-creators .rio-synthetic");
  await expect(eyebrow).toHaveText("Creators");
  await expect(eyebrow).toHaveCSS("font-size", "16px");
  await expect(eyebrow).toHaveCSS("color", "rgb(255, 255, 255)");
  const photo = await page.locator(".rio-creator-photo img").evaluate((node) => getComputedStyle(node).objectFit);
  expect(photo).toBe("cover");
});

test("SV9 the phone sub-nav is a pill row and the tab is named Library", async ({ page }) => {
  await install(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/library");
  await expect(page.locator(".rio-links")).toHaveCSS("position", "fixed");
  await expect(page.getByRole("navigation", { name: "Pages" }).getByRole("link", { name: "Training" })).toHaveCount(0);
  const tab = page.getByRole("navigation", { name: "Pages" }).getByRole("link", { name: "Library", exact: true });
  await expect(tab).toHaveAttribute("aria-current", "page");
  const pill = page.getByRole("navigation", { name: "Library" }).getByRole("link", { name: "Stretching" });
  await expect(pill).toBeVisible();
  await expect.poll(async () => pill.evaluate((node) => getComputedStyle(node).borderRadius)).toBe("999px");
});

test("SV10 library groups jump and collapse", async ({ page }) => {
  await install(page);
  await page.goto("/library");
  const jumps = page.getByRole("navigation", { name: "Workout groups" });
  await expect(jumps.getByRole("link", { name: "Aerobic" })).toHaveAttribute("href", "#lib-aerobic");
  await expect(jumps.getByRole("link", { name: "Speed endurance" })).toHaveAttribute("href", "#lib-speed-endurance");
  const speed = page.locator("#lib-speed-endurance");
  await expect(speed.getByText("6 × 400 m, 90 s rest")).toBeHidden();
  await speed.locator("summary").click();
  await expect(speed.getByText("6 × 400 m, 90 s rest")).toBeVisible();
  await speed.locator("summary").click();
  await expect(speed.getByText("6 × 400 m, 90 s rest")).toBeHidden();
  await jumps.getByRole("link", { name: "Speed endurance" }).click();
  await expect(speed.getByText("6 × 400 m, 90 s rest")).toBeVisible();
});
