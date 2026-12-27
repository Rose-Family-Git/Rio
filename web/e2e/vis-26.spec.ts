import { expect, test } from "@playwright/test";
import { AUTH_PHOTO } from "../lib/auth-photo";
import { SUPPORT_COPY } from "../lib/support-copy";

test("the splash hero is in the first HTML and the support line is honest", async ({ request, page }) => {
  const response = await request.get("/");
  expect(response.status()).toBe(200);
  const html = await response.text();
  const photo = html.indexOf('class="rio-splash-photo"');
  const headline = html.indexOf("<h1>");
  expect(photo).toBeGreaterThan(-1);
  expect(headline).toBeGreaterThan(photo);
  expect(html.toLowerCase()).toContain('fetchpriority="high"');
  expect(html).not.toContain("chasejrose5@gmail.com");

  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Your Race, Your Plan, Your Result" })).toBeVisible();
  await expect(page.getByText(SUPPORT_COPY)).toHaveCount(0);
  await page.goto("/about");
  await expect(page.getByText(SUPPORT_COPY).first()).toBeVisible();
  await expect(page.getByRole("link", { name: "riorunning.app@gmail.com" }).first()).toHaveAttribute(
    "href",
    "mailto:riorunning.app@gmail.com",
  );
  await page.goto("/");
  const hero = await page.locator(".rio-splash h1").evaluate((node) => getComputedStyle(node).animationName);
  expect(hero).toBe("none");
});

test("auth screens use the splash photo pattern and the same support line", async ({ request, page }) => {
  const response = await request.get("/sign-in?skip=1");
  expect(response.status()).toBe(200);
  const html = await response.text();
  expect(html).toContain('rel="preload"');
  expect(html).toContain('as="image"');
  expect(html).toContain(AUTH_PHOTO.srcSet);
  expect(html.toLowerCase()).toContain('fetchpriority="high"');
  expect(html).toContain('class="rio-auth-photo"');
  expect(html).not.toContain("startup-track");
  const image = html.indexOf('as="image"');
  const font = html.indexOf('as="font"');
  expect(image).toBeGreaterThan(-1);
  expect(font).toBeGreaterThan(-1);
  expect(image).toBeLessThan(font);

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/sign-in?skip=1");
  await expect(page.getByRole("heading", { name: "Log in" })).toBeVisible();
  await expect(page.getByText(SUPPORT_COPY).first()).toBeVisible();
  await expect(page.getByText(/Not medical advice/)).toBeVisible();
  await expect(page.getByText("Photo by Steve Pancrate on Pexels")).toBeVisible();
  const photo = page.locator(".rio-auth-photo");
  await expect(photo).toHaveAttribute("fetchpriority", "high");
  const src = await photo.evaluate((node) => (node as HTMLImageElement).currentSrc);
  expect(src).toMatch(/login-800\.webp$/);
  expect(src).not.toContain("startup-track");

  await page.goto("/create-account");
  await expect(page.getByRole("heading", { name: "Create account" })).toBeVisible();
  await expect(page.locator(".rio-auth-photo")).toBeVisible();
  await expect(page.getByText(SUPPORT_COPY).first()).toBeVisible();
});
