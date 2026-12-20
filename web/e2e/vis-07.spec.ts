import { expect, test, type Page, type Route } from "@playwright/test";

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada",
  role: "athlete",
  kind: "local",
  today: "2026-11-10",
  prefs: {
    easy_pace: "7:25",
    easy_pace_unit: "mi",
    intro_seen: true,
    no_watch: false,
    confirm_adapt: false,
    timezone: "America/Los_Angeles",
    date_format: "short",
    pace_units: "mi",
    units: "miles",
    show_ids: false,
    compact: false,
    theme: "system",
  },
};

function ratio(fg: string, bg: string): number {
  const channel = (value: number) => {
    const s = value / 255;
    return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  };
  const lum = (color: string) => {
    const match = color.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)/);
    if (!match) return 0;
    return 0.2126 * channel(Number(match[1])) + 0.7152 * channel(Number(match[2])) + 0.0722 * channel(Number(match[3]));
  };
  const a = lum(fg);
  const b = lum(bg);
  const [hi, lo] = a > b ? [a, b] : [b, a];
  return (hi + 0.05) / (lo + 0.05);
}

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

async function install(page: Page) {
  const person = structuredClone(athlete);
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.port !== "8000") {
      await route.continue();
      return;
    }
    const path = url.pathname;
    if (path === "/auth/session" || path === "/auth/me") return json(route, person);
    if (path === "/auth/sign-out") return json(route, { ok: true });
    if (path === "/settings" && route.request().method() === "PATCH") {
      const body = route.request().postDataJSON() as { theme?: string };
      if (body.theme === "light" || body.theme === "dark" || body.theme === "system") person.prefs.theme = body.theme;
      return json(route, person);
    }
    if (path === "/heart-rate") {
      return json(route, {
        method: "karvonen",
        method_label: "Karvonen",
        method_sentence: "Zones use the Karvonen (heart rate reserve) method.",
        safety: "Not medical advice.",
        no_monitor: true,
        resting_hr: null,
        max_hr: null,
        custom: false,
        zones: [],
        strava_prefill: { resting_hr: null, max_hr: null, available: false, note: "" },
      });
    }
    if (path === "/seasons/current") return json(route, { detail: "No season." }, 404);
    if (path === "/home") return json(route, { today: person.today, athlete: person, hello: "Hey Ada", season: null, copy: "" });
    return json(route, {});
  });
}

test("a theme change snaps and the save is a toast", async ({ page }) => {
  await install(page);
  await page.goto("/settings");
  await page.getByRole("tab", { name: "Training & logging" }).click();
  await page.locator("summary", { hasText: "Preferences" }).click();
  const group = page.getByRole("group", { name: "Appearance" });
  const labels = group.locator("label");
  const type = await labels.evaluateAll((nodes) =>
    nodes.map((node) => {
      const style = getComputedStyle(node);
      const box = node.getBoundingClientRect();
      return {
        size: style.fontSize,
        height: Math.round(box.height),
        width: Math.round(box.width),
      };
    }),
  );
  expect(type).toHaveLength(3);
  for (const label of type) {
    expect(label.size).toBe("16px");
    expect(label.height).toBeGreaterThanOrEqual(44);
    expect(label.width).toBeGreaterThanOrEqual(44);
  }
  const light = group.getByText("Light", { exact: true });
  await light.scrollIntoViewIfNeeded();
  const before = await light.boundingBox();
  await light.hover();
  const hovered = await light.boundingBox();
  expect(Math.abs((hovered?.height || 0) - (before?.height || 0))).toBeLessThan(0.5);
  expect(Math.abs((hovered?.width || 0) - (before?.width || 0))).toBeLessThan(0.5);
  expect(Math.abs((hovered?.y || 0) - (before?.y || 0))).toBeLessThan(1);

  await page.evaluate(() => document.documentElement.classList.add("theme-fade"));
  const duration = await page.locator("body").evaluate((el) => getComputedStyle(el).transitionDuration);
  expect(duration === "0s").toBeTruthy();

  await group.getByRole("radio", { name: "Dark" }).check();
  const toast = page.locator(".rio-toast");
  await expect(toast).toHaveText("Saved");
  await expect(toast).toHaveAttribute("role", "status");
  await expect(toast).toHaveAttribute("data-surface", "toast");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  const paint = await toast.evaluate((el) => {
    const style = getComputedStyle(el);
    return { fg: style.color, bg: style.backgroundColor, opacity: style.opacity };
  });
  expect(Number(paint.opacity)).toBe(1);
  expect(ratio(paint.fg, paint.bg)).toBeGreaterThanOrEqual(4.5);
});
