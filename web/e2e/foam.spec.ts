import { expect, test, type Page, type Route } from "@playwright/test";
import { FOAM_DISCLAIMER, foamRoutine } from "../lib/foam-content";
import { MEDICAL_NOTE } from "../lib/glossary";

const today = "2026-11-10";

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada",
  role: "athlete",
  kind: "local",
  today,
  next_session: today,
  prefs: { timezone: "America/Los_Angeles", intro_seen: true, compact: false },
};

const quality = {
  date: today,
  day_of_week: "Tuesday",
  template_id: "se_400_r90_x6",
  reason_codes: ["phase_4"],
};

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function install(page: Page) {
  const completions: { date: string }[] = [];
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    const method = route.request().method();
    if (path === "/auth/me") return json(route, athlete);
    if (path === "/auth/sign-out") return json(route, { ok: true });
    if (path === "/seasons/current") {
      return json(route, {
        today,
        inputs: { current_time: "2:05.0", start_date: "2026-11-08", goal_time: "1:58.0", goal_date: "2026-12-19" },
        plan: { sessions: [quality] },
      });
    }
    if (path === "/sessions/2026-11-10") {
      return json(route, {
        date: today,
        session: { ...quality, week_number: 1 },
        actual: null,
        quality: true,
        note: null,
        viewed: true,
        digest: "digest-1",
        label: "6 × 400 m",
        structure: "6 × 400 m, 90 s rest",
        target: "Hit the session.",
        reasons: ["Hard day"],
        shown_date: today,
        prescription: { line: "6 × 400 m", tolerance: "", block: "", average: "" },
        logging: "times",
        confirm_adapt: false,
        show_id: false,
        boxes: 0,
        seed: [],
        summary: "",
        match: null,
        heart_rate: "",
      });
    }
    if (path === "/foam" && method === "GET") return json(route, { today, completions });
    if (path === "/foam/completions" && method === "POST") {
      const payload = route.request().postDataJSON() as { done?: boolean };
      const index = completions.findIndex((row) => row.date === today);
      if (payload.done === false) {
        if (index >= 0) completions.splice(index, 1);
      } else if (index < 0) completions.push({ date: today });
      return json(route, { today, completions: [...completions] });
    }
    return json(route, { detail: "Not mocked." }, 404);
  });
}

test("foam rolling renders before the session is known", async ({ page }) => {
  let release: () => void = () => undefined;
  const hold = new Promise<void>((resolve) => {
    release = resolve;
  });
  const hits: string[] = [];
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    hits.push(url.pathname);
    if (url.pathname === "/auth/session" || url.pathname === "/auth/me") {
      await hold;
      return json(route, { ...athlete, prefs: { ...athlete.prefs, compact: true } });
    }
    return json(route, { detail: "Not mocked." }, 404);
  });
  await page.goto("/foam");
  await expect(page.getByRole("heading", { name: "Foam rolling", exact: true })).toBeVisible();
  await expect(page.getByText(FOAM_DISCLAIMER)).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Browse full foam rolling library" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Calves", exact: true })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Feet", exact: true })).toHaveCount(0);
  await expect(page.locator(".page-skeleton")).toHaveCount(0);
  await expect(page.locator(".rio-skel")).toHaveCount(0);
  await expect(page.locator(".is-compact")).toHaveCount(0);
  await expect(page.getByText(athlete.email)).toHaveCount(0);
  await expect(page.getByText(athlete.display_name)).toHaveCount(0);
  await expect(page.getByRole("navigation", { name: "Library" })).toHaveCount(0);
  await expect(page.getByRole("navigation", { name: "Pages" })).toHaveCount(0);
  expect(hits.filter((path) => path !== "/auth/session" && path !== "/auth/me")).toEqual([]);
  release();
  await expect(page.locator(".page-foam.is-compact")).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Library" }).getByRole("link", { name: "Foam rolling" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  await expect(page.locator(".page-skeleton, .rio-skel")).toHaveCount(0);
});

test("a signed-out foam visit still redirects", async ({ page }) => {
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    if (url.pathname === "/auth/session") return json(route, { signed_in: false });
    if (url.pathname === "/auth/me") return json(route, { detail: "Sign in again." }, 401);
    return json(route, { detail: "Not mocked." }, 404);
  });
  await page.goto("/foam");
  await expect(page).toHaveURL(/\/sign-in$/);
  await expect(page.getByRole("heading", { name: "Foam rolling", exact: true })).toHaveCount(0);
  await expect(page.getByText(athlete.email)).toHaveCount(0);
  await expect(page.getByText(athlete.display_name)).toHaveCount(0);
});

test("foam rolling follows a hard day and lists every area", async ({ page }) => {
  await install(page);
  await page.goto("/foam");
  await expect(page.getByRole("heading", { name: "Foam rolling", exact: true })).toBeVisible();
  await expect(page.getByText(MEDICAL_NOTE).first()).toBeVisible();
  await expect(page.getByText(FOAM_DISCLAIMER)).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Today's routine" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Library" }).getByRole("link", { name: "Foam rolling" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  await expect(page.getByRole("heading", { name: "Calves", exact: true })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "IT band", exact: true })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Feet", exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "Browse full foam rolling library" }).click();
  await expect(page.getByRole("heading", { name: "Calves", exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "IT band", exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Feet", exact: true })).toBeVisible();

  if (process.env.RIO_SHOTS) {
    await page.setViewportSize({ width: 1280, height: 1100 });
    await page.screenshot({ path: `${process.env.RIO_ARTIFACTS || "test-results"}/pr-c-foam-desktop.png` });
    await page.setViewportSize({ width: 390, height: 844 });
    await page.screenshot({ path: `${process.env.RIO_ARTIFACTS || "test-results"}/pr-c-foam-phone.png` });
  }

  const routine = foamRoutine(today, [quality]);
  await page.goto(`/session?date=${today}`);
  await page.getByRole("tab", { name: "Warm-up & details" }).click();
  await page.getByRole("button", { name: "Foam rolling", exact: true }).click();
  const block = page.getByRole("region", { name: "Foam rolling" });
  await expect(block.getByText(FOAM_DISCLAIMER)).toHaveCount(0);
  await expect(block.getByText("After this workout · 7 min")).toBeVisible();
  await expect(block.getByText(`${routine.areas[0]?.name} · 1 min`)).toBeVisible();
  await block.getByRole("button", { name: "Mark done" }).click();
  await expect(block.getByRole("button", { name: "Done" })).toBeVisible();

  if (process.env.RIO_SHOTS) {
    await page.setViewportSize({ width: 1280, height: 1000 });
    await block.evaluate((element) => element.scrollIntoView({ block: "center" }));
    await page.screenshot({ path: `${process.env.RIO_ARTIFACTS || "test-results"}/pr-c-session-desktop.png` });
    await page.setViewportSize({ width: 390, height: 844 });
    await block.evaluate((element) => element.scrollIntoView({ block: "center" }));
    await page.screenshot({ path: `${process.env.RIO_ARTIFACTS || "test-results"}/pr-c-session-phone.png` });
  }
});
