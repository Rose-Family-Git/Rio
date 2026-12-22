import { expect, test, type Page, type Route } from "@playwright/test";

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada",
  username: "lane4",
  role: "athlete",
  kind: "local",
  today: "2026-11-10",
  next_session: "2026-11-10",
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

const coach = { ...athlete, id: "coach-1", email: "coach@example.com", display_name: "Coach Kim", role: "coach" };
const admin = { ...athlete, id: "admin", email: "admin@example.com", display_name: "Ada Admin", role: "admin" };

const TABS = ["Home", "Plan", "Activity", "Library", "More"] as const;
const TEAMS_ORIGIN = "http://127.0.0.1:3017";

type Who = "athlete" | "coach" | "admin";

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function signedIn(page: Page, who: Who = "athlete", holdReview = false) {
  const person = who === "coach" ? coach : who === "admin" ? admin : athlete;
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    const method = route.request().method();
    if (path === "/auth/me" || path === "/auth/session") return json(route, person);
    if (path === "/auth/sign-out") return json(route, { ok: true });
    if (path === "/seasons/current") return json(route, { detail: "No current season." }, 404);
    if (path === "/settings") return json(route, person);
    if (path === "/home") {
      return json(route, { today: person.today, athlete: person, hello: "Hey", strava_offer: false, copy: "", season: null });
    }
    if (path === "/username" && method === "GET") {
      return json(route, { username: "lane4", can_change: true, next_change_on: null, needs_username: false });
    }
    if (path === "/reviews/me") {
      if (holdReview) await new Promise((resolve) => setTimeout(resolve, 2500));
      return json(route, { review: null, form_token: "100.token", hidden_field: "website" });
    }
    if (path === "/heart-rate") {
      return json(route, { no_monitor: false, resting_hr: null, max_hr: null });
    }
    if (path === "/intervals/status") return json(route, { connected: false });
    if (path === "/email/unsubscribe") return json(route, { ok: true });
    if (path === "/coach-requests/me") return json(route, { request: null, reason_code: "coach_request_none" });
    if (path === "/teams/mine") {
      if (who === "coach") {
        return json(route, { teams: [{ team_id: "team-1" }], membership: null, notices: [], reason_code: "teams_mine" });
      }
      return json(route, { teams: [], membership: null, proposals: [], changes: [], notices: [], reason_code: "teams_mine" });
    }
    if (path === "/teams/team-1/roster") {
      return json(route, { team_id: "team-1", athletes: [], strava_note: "", reason_code: "coach_roster" });
    }
    if (path === "/admin/accounts") return json(route, { available: true, accounts: [] });
    if (path === "/admin/membership") return json(route, { available: true, memberships: [], reason_code: "admin_membership_read" });
    if (path === "/admin/hero") return json(route, { photos: [] });
    if (path === "/admin/reviews") return json(route, { reviews: [], total: 0 });
    if (path === "/fixtures") return json(route, { fixtures: [] });
    if (path.startsWith("/sessions/")) return json(route, { detail: "No session." }, 404);
    return json(route, { detail: "Not mocked." }, 404);
  });
}

async function shell(page: Page) {
  return page.evaluate(() => {
    const links = document.querySelector(".rio-links");
    const sub = document.querySelector(".rio-subnav");
    const visible = (node: Element) => getComputedStyle(node).display !== "none";
    const tabs = [...(links?.querySelectorAll(":scope > a") ?? [])]
      .filter(visible)
      .map((node) => (node.textContent || "").trim());
    const active = [...(links?.querySelectorAll(":scope > a.is-active") ?? [])]
      .filter(visible)
      .map((node) => (node.textContent || "").trim());
    const current = [...(links?.querySelectorAll(":scope > a[aria-current='page']") ?? [])]
      .filter(visible)
      .map((node) => (node.textContent || "").trim());
    const pills = [...(sub?.querySelectorAll("a") ?? [])].map((node) => {
      const box = node.getBoundingClientRect();
      return {
        label: (node.textContent || "").trim(),
        width: box.width,
        scrollWidth: node.scrollWidth,
        current: node.getAttribute("aria-current"),
      };
    });
    const pinned = [...document.querySelectorAll("body *")].filter((node) => {
      const style = getComputedStyle(node);
      if (style.position !== "fixed") return false;
      const box = node.getBoundingClientRect();
      return box.height > 24 && box.bottom >= window.innerHeight - 2 && box.width >= window.innerWidth - 2;
    }).length;
    const tabWidths = [...(links?.querySelectorAll(":scope > a") ?? [])]
      .filter(visible)
      .filter((node) => ["Home", "Plan", "Activity", "Library", "More"].includes((node.textContent || "").trim()))
      .map((node) => node.getBoundingClientRect().width);
    const menuWidth = links?.querySelector(".rio-overflow-toggle")?.getBoundingClientRect().width ?? 0;
    return {
      tabs,
      active,
      current,
      pills,
      pinned,
      widths: [...tabWidths, menuWidth],
      subPosition: sub ? getComputedStyle(sub).position : "",
      subOverflow: sub ? getComputedStyle(sub).overflowX : "",
      subScrollbar: sub ? getComputedStyle(sub).scrollbarWidth : "",
      subScrollWidth: sub ? sub.scrollWidth : 0,
      subClientWidth: sub ? sub.clientWidth : 0,
    };
  });
}

async function ready(page: Page) {
  await expect(page.getByRole("button", { name: "Menu" })).toBeVisible();
  await expect(page.locator(".rio-links")).toBeVisible();
  await expect
    .poll(async () => {
      const view = await shell(page);
      return view.tabs.filter((name) => TABS.includes(name as (typeof TABS)[number]));
    })
    .toEqual([...TABS]);
}

async function expectTab(page: Page, path: string, tab: string | null) {
  await ready(page);
  const view = await shell(page);
  expect(view.tabs.filter((name) => TABS.includes(name as (typeof TABS)[number])), path).toEqual([...TABS]);
  expect(view.pinned, path).toBe(1);
  expect(view.current, path).toHaveLength(tab ? 1 : 0);
  expect(view.active, path).toHaveLength(tab ? 1 : 0);
  if (tab) {
    expect(view.current[0], path).toBe(tab);
    expect(view.active[0], path).toBe(tab);
  }
  if (view.widths.length) {
    const min = Math.min(...view.widths);
    const max = Math.max(...view.widths);
    expect(max - min, `${path} widths`).toBeLessThanOrEqual(1);
  }
  if (view.pills.length) {
    expect(view.subPosition, path).toBe("relative");
    expect(view.subOverflow, path).toBe("auto");
    expect(view.subScrollbar, path).toBe("none");
    const marked = view.pills.filter((pill) => pill.current === "page");
    expect(marked.length, path).toBeLessThanOrEqual(1);
    for (const pill of view.pills) {
      expect(pill.label.length, path).toBeGreaterThan(0);
      expect(pill.label.includes("…"), `${path} ${pill.label}`).toBe(false);
      expect(pill.scrollWidth, `${path} ${pill.label}`).toBeLessThanOrEqual(Math.ceil(pill.width) + 1);
    }
  }
}

const ATHLETE_ROUTES: [string, string | null][] = [
  ["/home", "Home"],
  ["/intro", "Home"],
  ["/start", "Home"],
  ["/heart-rate", "Home"],
  ["/easy-pace", "Home"],
  ["/watch", "Home"],
  ["/plan", "Plan"],
  ["/session", "Plan"],
  ["/session?date=2026-11-10", "Plan"],
  ["/activity", "Activity"],
  ["/library", "Library"],
  ["/stretch", "Library"],
  ["/recovery", "Library"],
  ["/core", "Library"],
  ["/foam", "Library"],
  ["/more", "More"],
  ["/past-seasons", "More"],
  ["/when-to-start", "More"],
  ["/profile", "More"],
  ["/settings", "More"],
  ["/review", "More"],
  ["/review?source=standing_link", "More"],
  ["/guide", "More"],
  ["/about", "More"],
  ["/creators", "More"],
  ["/reviews", null],
  ["/unsubscribe?u=ada&s=sig", null],
];

test("CLEAN-02 phone routes mark the parent tab and keep one bottom bar", async ({ page }) => {
  await signedIn(page);
  await page.setViewportSize({ width: 375, height: 812 });
  for (const [path, tab] of ATHLETE_ROUTES) {
    await page.goto(path);
    await expectTab(page, path, tab);
  }
});

test("CLEAN-02 /settings marks More and only the Settings pill", async ({ page }) => {
  await signedIn(page);
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/settings");
  await expectTab(page, "/settings", "More");
  await expect(page.getByRole("navigation", { name: "More" }).getByRole("link", { name: "Settings" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  await expect(page.locator(".rio-subnav a[aria-current='page']")).toHaveCount(1);
});

test("CLEAN-02 /review marks More while loading and with the standing query", async ({ page }) => {
  await signedIn(page, "athlete", true);
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/review?source=standing_link");
  await expect(page.getByText("Loading")).toBeVisible();
  await expectTab(page, "/review loading", "More");
  await expect(page.getByRole("heading", { name: "Review Rio" })).toBeVisible();
  await expectTab(page, "/review?source=standing_link", "More");
  await expect(page.getByRole("navigation", { name: "More" }).getByRole("link", { name: "Review Rio" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  await page.goto("/review");
  await expectTab(page, "/review", "More");
});

test("CLEAN-02 extra phone sizes keep the pinned bar and parent tabs", async ({ page }) => {
  await signedIn(page);
  for (const size of [
    { width: 320, height: 568 },
    { width: 390, height: 844 },
  ]) {
    await page.setViewportSize(size);
    for (const [path, tab] of [
      ["/heart-rate", "Home"],
      ["/session", "Plan"],
      ["/start", "Home"],
      ["/settings", "More"],
      ["/review?source=standing_link", "More"],
      ["/reviews", null],
    ] as [string, string | null][]) {
      await page.goto(path);
      await expectTab(page, `${size.width} ${path}`, tab);
    }
  }
});

test("CLEAN-02 last controls on /settings and /library scroll above the bottom bar", async ({ page }) => {
  await signedIn(page);
  await page.setViewportSize({ width: 375, height: 812 });
  for (const path of ["/settings", "/library"]) {
    await page.goto(path);
    await ready(page);
    const gap = await page.evaluate(() => {
      window.scrollTo(0, document.documentElement.scrollHeight);
      const bar = document.querySelector(".rio-links")?.getBoundingClientRect();
      const nodes = [...document.querySelectorAll("main a, main button, main input, main select, main textarea")].filter(
        (node) => {
          const style = getComputedStyle(node);
          return style.display !== "none" && style.visibility !== "hidden" && (node as HTMLElement).offsetParent !== null;
        },
      );
      const last = nodes.at(-1) as HTMLElement | undefined;
      const box = last?.getBoundingClientRect();
      return { barTop: bar?.top ?? 0, lastBottom: box?.bottom ?? 0, found: Boolean(last && bar) };
    });
    expect(gap.found, path).toBe(true);
    expect(gap.lastBottom, path).toBeLessThanOrEqual(gap.barTop + 1);
  }
});

test("CLEAN-02 coach on a phone reaches Team, Settings, Profile, and Log out", async ({ page }) => {
  await signedIn(page, "coach");
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto(`${TEAMS_ORIGIN}/more`);
  await ready(page);
  await expect(page.getByRole("link", { name: "Team" }).first()).toBeVisible();
  await page.goto(`${TEAMS_ORIGIN}/team`);
  await expectTab(page, "/team", "More");
  await page.goto(`${TEAMS_ORIGIN}/teams`);
  await expectTab(page, "/teams", "More");
  await page.goto(`${TEAMS_ORIGIN}/more`);
  await page.getByRole("link", { name: "Settings" }).first().click();
  await expect(page).toHaveURL(/\/settings/);
  await page.goto(`${TEAMS_ORIGIN}/more`);
  await page.getByRole("link", { name: "Profile" }).first().click();
  await expect(page).toHaveURL(/\/profile/);
  await page.getByRole("button", { name: "Menu" }).click();
  await expect(page.locator("#rio-account-menu").getByRole("button", { name: "Log out" })).toBeVisible();
});

test("CLEAN-02 athlete coach sign-up marks More when teams are on", async ({ page }) => {
  await signedIn(page);
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto(`${TEAMS_ORIGIN}/coach-signup`);
  await expectTab(page, "/coach-signup", "More");
});

test("CLEAN-02 admin phone bar hides Admin and marks no tab", async ({ page }) => {
  await signedIn(page, "admin");
  await page.setViewportSize({ width: 375, height: 812 });
  for (const path of ["/admin", "/admin/reviews", "/last-session"]) {
    await page.goto(path);
    await expectTab(page, path, null);
    await expect(page.locator('.rio-links > a[href="/admin"]')).toBeHidden();
  }
  await page.goto("/more");
  await page.getByRole("button", { name: "Menu" }).click();
  await expect(page.locator("#rio-account-menu").getByRole("link", { name: "Admin" })).toBeVisible();
  await page.locator("#rio-account-menu").getByRole("link", { name: "Admin" }).click();
  await expect(page).toHaveURL(/\/admin$/);
});

test("CLEAN-02 desktop nav stays the same five links plus Admin for the admin account", async ({ page }) => {
  await signedIn(page, "admin");
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto("/guide");
  await expect(page.getByRole("button", { name: "Account" })).toBeVisible();
  const names = await page.locator(".rio-links > a").evaluateAll((nodes) =>
    nodes
      .filter((node) => getComputedStyle(node).display !== "none")
      .map((node) => (node.textContent || "").trim())
      .filter((name) => name !== "Start session"),
  );
  expect(names).toEqual(["Home", "Plan", "Library", "Activity", "More", "Admin"]);
  await expect(page.locator(".rio-links > a.is-active")).toHaveText("More");
  await page.goto("/admin");
  await expect(page.locator('.rio-links > a[href="/admin"]')).toBeVisible();
  await expect(page.locator('.rio-links > a[href="/admin"]')).toHaveClass(/is-active/);
  await expect(page.locator(".rio-links > a.is-active")).toHaveCount(1);
});
