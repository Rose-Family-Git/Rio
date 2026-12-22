import { expect, test, type Page, type Route } from "@playwright/test";

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada",
  role: "athlete",
  kind: "local",
  legal_accepted: true,
  today: "2026-12-21",
  prefs: { easy_pace: "7:45", easy_pace_unit: "mi", intro_seen: true, no_watch: false },
};

const easyHint = "Your last easy runs spent a lot of time above Zone 2. Easy days work best when they stay easy.";

function session(templateId: string, hint: string | null) {
  return {
    date: "2026-12-21",
    session: { date: "2026-12-21", template_id: templateId, week_number: 1 },
    actual: null,
    quality: templateId.startsWith("se_"),
    note: null,
    viewed: true,
    digest: "digest-1",
    label: templateId.startsWith("se_") ? "8 × 200 m" : "8 km easy, Zone 2",
    structure: "Synthetic session.",
    target: "Synthetic.",
    reasons: ["Easy running"],
    shown_date: "Dec 21, 2026",
    prescription: { line: "", tolerance: "", block: "", heart: null },
    logging: "times",
    confirm_adapt: false,
    show_id: false,
    boxes: 0,
    seed: [],
    summary: "",
    match: null,
    heart_rate: "",
    zones: {
      zones: [{ zone: 2, name: "Easy / long", seconds: 60 }],
      above_seconds: 0,
      target_zone: 2,
      warning: "You spent time above your Zone 2 on this run.",
    },
    hr_hint: hint ? { kind: "easy", copy: hint, alarm_colour: false } : null,
  };
}

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function install(page: Page, templateId: string, hint: string | null) {
  let signed = false;
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    if (path === "/auth/me") {
      if (!signed) return json(route, { detail: "Sign in again." }, 401);
      return json(route, athlete);
    }
    if (path === "/auth/google") return json(route, { detail: "Accounts are not available." }, 503);
    if (path === "/auth/sign-in") {
      signed = true;
      return json(route, { email: athlete.email, display_name: athlete.display_name, kind: "local" });
    }
    if (path === "/auth/sign-out") return json(route, { ok: true });
    if (path === "/heart-rate") {
      return json(route, {
        no_monitor: false,
        resting_hr: 60,
        max_hr: 180,
        zones: [],
        method: "karvonen",
        method_label: "Karvonen",
        method_sentence: "Zones use Karvonen.",
        safety: "Not medical advice.",
      });
    }
    if (path === "/hr-consent") {
      return json(route, { streams_opt_in: false, no_monitor: false, opt_in_at: null, opt_in_version: null });
    }
    if (path === "/seasons/current") return json(route, { today: athlete.today, inputs: {}, digest: "digest-1" });
    if (path.startsWith("/sessions/")) return json(route, session(templateId, hint));
    if (path === "/activities") return json(route, { rows: [], logged: [], figures: {} });
    if (path === "/home") return json(route, { today: athlete.today, athlete, hello: "Hey Ada", season: null, copy: "" });
    return json(route, { detail: "Not mocked." }, 404);
  });
}

test("an easy day shows one calm hint in normal text", async ({ page }) => {
  await install(page, "aer_8000_r0_x1", easyHint);
  await page.goto("/sign-in?skip=1");
  await page.getByLabel("Email").fill(athlete.email);
  await page.getByLabel("Password", { exact: true }).fill("correct-horse");
  await page.getByRole("button", { name: "Log in" }).click();
  await page.goto("/session?date=2026-12-21");
  const hint = page.locator(".rio-hr-hint", { hasText: easyHint });
  await expect(hint).toBeVisible();
  await expect(hint).not.toHaveAttribute("role", "alert");
  const hintColor = await hint.evaluate((node) => getComputedStyle(node).color);
  const bodyColor = await page.locator("body").evaluate((node) => getComputedStyle(node).color);
  expect(hintColor).toBe(bodyColor);
});

test("an interval day does not show an HR hint or the zone warning", async ({ page }) => {
  await install(page, "se_200_r60_x8", easyHint);
  await page.goto("/sign-in?skip=1");
  await page.getByLabel("Email").fill(athlete.email);
  await page.getByLabel("Password", { exact: true }).fill("correct-horse");
  await page.getByRole("button", { name: "Log in" }).click();
  await page.goto("/session?date=2026-12-21");
  await expect(page.getByRole("heading", { name: "8 × 200 m" })).toBeVisible();
  await expect(page.getByText(easyHint)).toHaveCount(0);
  await expect(page.getByText("You spent time above your Zone 2 on this run.")).toHaveCount(0);
});
