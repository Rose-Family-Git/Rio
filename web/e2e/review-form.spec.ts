import { expect, test, type Page, type Route } from "@playwright/test";

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada Lovelace",
  username: "lane4",
  role: "athlete",
  kind: "local",
  today: "2026-11-10",
  prefs: { easy_pace: "7:45", easy_pace_unit: "mi", intro_seen: true, no_watch: false, preferred: "" },
};

type Stored = { body: string; pr: string; reason_code: string } | null;

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function install(page: Page, options?: { username?: string; review?: Stored; closed?: boolean; reason?: string }) {
  const user = structuredClone(athlete);
  user.username = options?.username ?? "lane4";
  let review = options?.review ?? null;
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    const method = route.request().method();
    if (path === "/auth/me" || path === "/auth/session") return json(route, user);
    if (path === "/auth/availability") return json(route, { mode: "local" });
    if (path === "/username" && method === "GET") {
      return json(route, { username: user.username, can_change: true, next_change_on: null, needs_username: user.username === "" });
    }
    if (path === "/reviews/me" && options?.closed) {
      return json(route, { detail: "Not found.", reason_code: "reviews_disabled" }, 404);
    }
    if (path === "/reviews/me") {
      return json(route, { review: view(review), form_token: "100.token", hidden_field: "website" });
    }
    if (path === "/reviews" && (method === "POST" || method === "PATCH")) {
      const body = route.request().postDataJSON() as { body?: string; pr?: string; website?: string; stars?: number };
      expect(body.website ?? "").toBe("");
      expect(body.stars).toBeGreaterThan(0);
      if (body.pr === "1:75") {
        return json(route, { detail: "That is not a time.", reason_code: "pr_refused" }, 400);
      }
      const reason = options?.reason || "published";
      review = { body: String(body.body || ""), pr: String(body.pr || ""), reason_code: reason };
      return json(route, {
        reason_code: reason,
        detail: reason === "published" ? "Your review is posted." : "This review is held and is not on the public page.",
        review: view(review),
        form_token: "200.token",
        hidden_field: "website",
      });
    }
    return json(route, { detail: "Not mocked." }, 404);
  });
}

function view(review: Stored) {
  if (!review) return null;
  return {
    id: "review-1",
    body: review.body,
    pr: review.pr,
    pr_label: review.pr ? "self-reported" : "",
    pr_seconds: "",
    created_at: "2026-11-10T12:00:00Z",
    reason_code: review.reason_code,
    rule_version: 1,
  };
}

test("the form posts as the username with empty equal stars and an optional 800", async ({ page }) => {
  await install(page);
  await page.goto("/review");
  await expect(page.getByRole("heading", { name: "Review Rio" })).toBeVisible();
  await expect(page.getByText("Posting as lane4")).toBeVisible();
  await expect(page.getByText("Ada Lovelace")).toHaveCount(0);
  const group = page.getByRole("radiogroup", { name: "Star rating" });
  await expect(group).toBeVisible();
  const stars = page.getByRole("radio");
  await expect(stars).toHaveCount(5);
  for (const star of await stars.all()) await expect(star).not.toBeChecked();
  const boxes = await page.locator(".rio-review-star").evaluateAll((nodes) =>
    nodes.map((node) => {
      const box = node.getBoundingClientRect();
      return { width: Math.round(box.width), height: Math.round(box.height) };
    }),
  );
  expect(boxes).toEqual([
    { width: 44, height: 44 },
    { width: 44, height: 44 },
    { width: 44, height: 44 },
    { width: 44, height: 44 },
    { width: 44, height: 44 },
  ]);
  await page.getByRole("radio", { name: "1 star" }).focus();
  await page.keyboard.press("ArrowRight");
  await expect(page.getByRole("radio", { name: "2 stars" })).toBeChecked();
  await page.getByLabel("Review").fill("The season was easy to follow.");
  await expect(page.getByLabel("800, optional")).toHaveValue("");
  await page.getByRole("button", { name: "Post review" }).click();
  await expect(page.getByRole("heading", { name: "Thanks, it's live" })).toBeVisible();
  await expect(page.getByText("Your review is posted.")).toBeVisible();
  await expect(page.getByText("Posting as lane4")).toBeVisible();
  await expect(page.getByText("The season was easy to follow.")).toBeVisible();
});

test("a bad 800 stays on the form and a held review shows the held state", async ({ page }) => {
  await install(page, { reason: "held_medical" });
  await page.goto("/review");
  await page.getByRole("radio", { name: "3 stars" }).check();
  await page.getByLabel("Review").fill("A note about the season.");
  await page.getByLabel("800, optional").fill("1:75");
  await page.getByRole("button", { name: "Post review" }).click();
  await expect(page.getByText("That is not a time.")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Review Rio" })).toBeVisible();
  await page.getByLabel("800, optional").fill("");
  await page.getByRole("button", { name: "Post review" }).click();
  const held = page.getByRole("status");
  await expect(held.getByRole("heading", { name: "Held" })).toBeVisible();
  await expect(held.getByText("This review is held and is not on the public page.")).toBeVisible();
});

test("an existing hold opens on the held state", async ({ page }) => {
  await install(page, { review: { body: "Kept off the page.", pr: "", reason_code: "fake" } });
  await page.goto("/review");
  await expect(page.getByRole("heading", { name: "Held" })).toBeVisible();
  await expect(page.getByText("This review is held and is not on the public page.")).toBeVisible();
  await expect(page.getByText("Kept off the page.")).toBeVisible();
  await expect(page.getByText("self-reported")).toHaveCount(0);
});

test("reduced motion shows the live state without an animation", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await install(page);
  await page.goto("/review");
  await page.getByRole("radio", { name: "5 stars" }).check();
  await page.getByLabel("Review").fill("A steady season.");
  await page.getByRole("button", { name: "Post review" }).click();
  const live = page.locator(".rio-review-live");
  await expect(live.getByRole("heading", { name: "Thanks, it's live" })).toBeVisible();
  const motion = await live.evaluate((node) => getComputedStyle(node).animationName);
  expect(motion === "none" || motion === "").toBeTruthy();
});

test("reviews off is a missing page, and no username asks for one", async ({ page }) => {
  await install(page, { closed: true });
  await page.goto("/review");
  await expect(page.getByRole("heading", { name: "Page not found" })).toBeVisible();
  await expect(page.getByRole("radiogroup")).toHaveCount(0);

  await install(page, { username: "" });
  await page.goto("/review?source=standing_link");
  await expect(page.getByRole("heading", { name: "Pick a username" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Back" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Close" })).toBeVisible();
  await expect(page.getByText("Ada Lovelace")).toHaveCount(0);
});
