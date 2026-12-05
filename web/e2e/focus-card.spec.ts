import { devices, expect, test, type Page, type Route } from "@playwright/test";
import { FOCUS_CLIP_POSTER, FOCUS_CLIP_SRC } from "../lib/focus-clip";

const athlete = {
  id: "ada",
  email: "ada@example.com",
  display_name: "Ada",
  role: "athlete",
  kind: "local",
  today: "2026-11-10",
  next_session: "2026-11-10",
  prefs: { intro_seen: true, units: "miles", show_ids: false, compact: false },
};

async function install(page: Page) {
  await page.route("**/*", async (route: Route) => {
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
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          count: 1,
          families: [],
          workouts: [{ id: "se_400_r90_x6", description: "6 × 400 m, 90 s rest", capacity: "Speed endurance", family: "speed_endurance", phases: [4] }],
        }),
      });
      return;
    }
    if (url.pathname === "/library/se_400_r90_x6") {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: "se_400_r90_x6",
          name: "6 × 400 m, 90 s rest",
          description: "6 × 400 m, 90 s rest",
          sets_and_reps: "6 × 400 m · 90 s rest",
          steps: null,
          purpose: "build",
          pace: "Near goal 800",
        }),
      });
      return;
    }
    await route.fulfill({ status: 404, contentType: "application/json", body: JSON.stringify({ detail: "Not mocked." }) });
  });
}

const DEVICES = [
  { name: "iPhone 13", presentation: "sheet" },
  { name: "Pixel 7", presentation: "sheet" },
  { name: "Desktop Chrome", presentation: "card" },
] as const;

function deviceContext(name: (typeof DEVICES)[number]["name"]) {
  const device = devices[name];
  return {
    viewport: device.viewport,
    userAgent: device.userAgent,
    deviceScaleFactor: device.deviceScaleFactor,
    isMobile: device.isMobile,
    hasTouch: device.hasTouch,
    storageState: "./e2e/analytics-declined.json" as const,
  };
}

for (const item of DEVICES) {
  test(`${item.name}: a ${item.presentation} opens in 250 ms, then Play starts the poster clip`, async ({ browser }) => {
    const context = await browser.newContext(deviceContext(item.name));
    const page = await context.newPage();
    try {
      await install(page);
      const response = await page.goto("/library");
      const policy = response?.headers()["content-security-policy"] ?? "";
      expect(policy).toContain("media-src 'self'");
      expect(policy).not.toContain("youtube");
      expect(policy).not.toContain("vimeo");

      const poster = await page.request.get(FOCUS_CLIP_POSTER);
      const clip = await page.request.get(FOCUS_CLIP_SRC);
      expect(poster.status()).toBe(200);
      expect(clip.status()).toBe(200);

      await page.getByRole("button", { name: /6 × 400 m, 90 s rest/ }).click();
      const dialog = page.getByTestId("library-focus");
      await expect(dialog).toBeVisible();
      await dialog.evaluate((el) => Promise.all(el.getAnimations({ subtree: true }).map((animation) => animation.finished)));
      const viewport = page.viewportSize();
      const box = await dialog.boundingBox();
      expect(viewport).toBeTruthy();
      expect(box).toBeTruthy();
      if (!viewport || !box) return;

      const style = await dialog.evaluate((el) => {
        const css = getComputedStyle(el);
        const handle = el.querySelector(".rio-lib-focus-handle");
        return {
          radiusTop: css.borderTopLeftRadius,
          radiusRight: css.borderTopRightRadius,
          radiusBottom: css.borderBottomLeftRadius,
          animationName: css.animationName,
          animationDuration: css.animationDuration,
          handle: handle ? getComputedStyle(handle).display : "",
        };
      });
      expect(style.animationDuration === "0.25s" || style.animationDuration === "250ms").toBe(true);
      expect(style.radiusTop).toBe("16px");

      if (item.presentation === "sheet") {
        expect(style.animationName).toBe("rio-focus-sheet");
        expect(style.radiusBottom).toBe("0px");
        expect(style.handle).toBe("block");
        expect(box.x).toBeLessThan(2);
        expect(Math.abs(box.width - viewport.width)).toBeLessThan(2);
        expect(Math.abs(viewport.height - (box.y + box.height))).toBeLessThan(2);
        const covered = await page.evaluate(() => {
          const hit = document.elementFromPoint(window.innerWidth / 2, window.innerHeight - 8);
          return Boolean(hit?.closest("[data-testid='library-focus']"));
        });
        expect(covered).toBe(true);
      } else {
        expect(style.animationName).toBe("rio-focus-card");
        expect(style.radiusBottom).toBe("16px");
        expect(style.radiusRight).toBe("16px");
        expect(style.handle).toBe("none");
        expect(box.width).toBeLessThan(viewport.width - 32);
        expect(Math.abs(box.x - (viewport.width - (box.x + box.width)))).toBeLessThan(4);
        expect(Math.abs(box.y - (viewport.height - (box.y + box.height)))).toBeLessThan(4);
        const centred = await page.evaluate(() => {
          const hit = document.elementFromPoint(window.innerWidth / 2, window.innerHeight / 2);
          return Boolean(hit?.closest("[data-testid='library-focus']"));
        });
        expect(centred).toBe(true);
      }

      const video = dialog.locator("video");
      await expect(video).toHaveAttribute("poster", FOCUS_CLIP_POSTER);
      await expect(video).toHaveAttribute("src", FOCUS_CLIP_SRC);
      await expect(video).toHaveAttribute("preload", "none");
      await expect(video).not.toHaveAttribute("autoplay");
      await expect(video).toHaveJSProperty("paused", true);
      const play = dialog.getByRole("button", { name: "Play" });
      const playBox = await play.boundingBox();
      expect(playBox && playBox.width >= 44 && playBox.height >= 44).toBe(true);
      await page.screenshot({ path: `test-results/focus-${item.presentation}-poster.png` });
      await play.click();
      await expect(play).toHaveCount(0);
      await expect(video).toHaveJSProperty("controls", true);
      await expect.poll(async () => video.evaluate((el) => el instanceof HTMLVideoElement && !el.paused && el.currentTime > 0)).toBe(true);
      await page.screenshot({ path: `test-results/focus-${item.presentation}.png` });
    } finally {
      await context.close();
    }
  });
}

test("reduced motion shows the sheet without the open travel", async ({ browser }) => {
  const context = await browser.newContext({
    ...deviceContext("iPhone 13"),
    reducedMotion: "reduce",
  });
  const page = await context.newPage();
  try {
    await install(page);
    await page.goto("/library");
    await page.getByRole("button", { name: /6 × 400 m, 90 s rest/ }).click();
    const dialog = page.getByTestId("library-focus");
    await expect(dialog).toBeVisible();
    const style = await dialog.evaluate((el) => {
      const css = getComputedStyle(el);
      return { name: css.animationName, opacity: css.opacity, transform: css.transform };
    });
    expect(style.name).toBe("none");
    expect(style.opacity).toBe("1");
    expect(style.transform === "none" || style.transform === "matrix(1, 0, 0, 1, 0, 0)").toBe(true);
    await expect(dialog.getByRole("button", { name: "Play" })).toBeVisible();
  } finally {
    await context.close();
  }
});
