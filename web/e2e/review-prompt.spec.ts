import { expect, test, type Page, type Route } from "@playwright/test";
import { PROMPT_DETAIL, PROMPT_DISMISS, PROMPT_HEADING, PROMPT_WRITE } from "../lib/review-prompt.ts";

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada Lovelace",
  username: "lane4",
  role: "athlete",
  kind: "local",
  today: "2026-06-01",
  prefs: { easy_pace: "7:45", easy_pace_unit: "mi", intro_seen: true, no_watch: false, preferred: "" },
};

const home = {
  today: "2026-06-01",
  athlete,
  hello: "Hello",
  strava_offer: false,
  copy: "",
  season: {
    inputs: {
      current_time: "2:02.9",
      start_date: "2026-01-04",
      goal_time: "1:55.0",
      goal_date: "2026-06-21",
    },
    digest: "abc",
    view: { days_remaining: 20, phase: "5", mark: { week: 4, mark: "not_hitting" }, focus: "Speed" },
    phase: null,
    pace_status: "No runs yet",
    next: null,
    upcoming: [],
    next_days: [],
    notes: [],
  },
};

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function install(
  page: Page,
  options?: { ask?: boolean; source?: string; role?: string; skew?: boolean },
) {
  const ask = options?.ask ?? true;
  const source = options?.source ?? "block";
  const person = { ...athlete, role: options?.role ?? "athlete" };
  let opted = false;
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    const method = route.request().method();
    if (path === "/auth/me" || path === "/auth/session") return json(route, person);
    if (path === "/auth/availability") return json(route, { mode: "local" });
    if (path === "/heart-rate") return json(route, { no_monitor: true, resting_hr: null, max_hr: null, zones: [] });
    if (path === "/home") return json(route, { ...home, athlete: person });
    if (path === "/username" && method === "GET") {
      return json(route, { username: "lane4", can_change: true, next_change_on: null, needs_username: false });
    }
    if (path === "/reviews/me") {
      return json(route, { review: null, form_token: "100.token", hidden_field: "rio_hp_field" });
    }
    if (path === "/reviews/prompt" && method === "GET") {
      const standing = url.searchParams.get("standing") === "1";
      const asked = ask && !opted;
      return json(route, {
        ask: asked,
        reason_code: opted ? "prompt_opted_out" : asked ? "prompt_ask" : "prompt_week_one",
        source: asked ? (standing ? "standing_link" : source) : "",
        detail: PROMPT_DETAIL,
      });
    }
    if (path === "/reviews/prompt" && method === "POST") {
      const body = route.request().postDataJSON() as { action?: string };
      if (body.action === "opt_out") {
        opted = true;
        return json(route, { ask: false, reason_code: "prompt_opted_out", source: "", detail: "Don't ask again is on." });
      }
      return json(route, { ask: false, reason_code: "prompt_shown", source: source, detail: "The review prompt is recorded." });
    }
    if (path === "/admin/reviews/skew") {
      return json(route, {
        sources: [
          { source: "block", count: 30, shown: true, stars: { "1": 2, "2": 3, "3": 5, "4": 10, "5": 10 } },
          { source: "season_end", count: 12, shown: false },
          { source: "standing_link", count: 4, shown: false },
        ],
        minimum: 30,
        reason_code: "prompt_skew",
      });
    }
    return json(route, {});
  });
}

test("the prompt card is the same words after a block and ignores the session mark", async ({ page }) => {
  await install(page, { source: "block" });
  await page.goto("/home");
  const card = page.getByRole("region", { name: PROMPT_HEADING });
  await expect(card).toBeVisible();
  await expect(card.getByRole("heading", { name: PROMPT_HEADING })).toBeVisible();
  await expect(card.getByText(PROMPT_DETAIL)).toBeVisible();
  await expect(page.getByText("Not hitting")).toBeVisible();
  await expect(card.getByText("Not hitting")).toHaveCount(0);
  await expect(card.getByText("Smashing")).toHaveCount(0);
  await expect(card.getByRole("link", { name: PROMPT_WRITE })).toHaveAttribute("href", "/review?source=block");
  await card.getByRole("button", { name: PROMPT_DISMISS }).click();
  await expect(card).toHaveCount(0);
});

test("week 1 shows no card, and the standing link can ask with the same words", async ({ page }) => {
  await install(page, { ask: false });
  await page.goto("/home");
  await expect(page.getByText("Last timed effort")).toBeVisible();
  await expect(page.getByRole("region", { name: PROMPT_HEADING })).toHaveCount(0);

  await page.unroute("**/*");
  await install(page, { ask: true, source: "standing_link" });
  await page.goto("/review?source=standing_link");
  const card = page.getByRole("region", { name: PROMPT_HEADING });
  await expect(card).toBeVisible();
  await expect(card.getByText(PROMPT_DETAIL)).toBeVisible();
  await expect(page.getByRole("heading", { name: PROMPT_HEADING, level: 1 })).toBeVisible();
  await expect(card.getByText("pace")).toHaveCount(0);
});

test("the skew panel draws a distribution only at 30 reviews", async ({ page }) => {
  await install(page, { role: "admin" });
  await page.goto("/admin/reviews/skew");
  await expect(page.getByRole("heading", { name: "Review sources" })).toBeVisible();
  const block = page.getByRole("region", { name: "After a block" });
  await expect(block.getByText("30 reviews")).toBeVisible();
  await expect(block.getByRole("cell", { name: "10", exact: true })).toHaveCount(2);
  const season = page.getByRole("region", { name: "Season end" });
  await expect(season.getByText("Not enough reviews to show this distribution.")).toBeVisible();
  await expect(season.getByRole("table")).toHaveCount(0);
  const link = page.getByRole("region", { name: "Standing link" });
  await expect(link.getByText("4 reviews")).toBeVisible();
  await expect(link.getByRole("table")).toHaveCount(0);
});
