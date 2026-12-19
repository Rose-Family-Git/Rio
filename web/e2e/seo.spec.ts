import { expect, test } from "@playwright/test";
import { LANDING_HEADLINE, PUBLIC_PAGE, canonicalUrl } from "../lib/public-meta";
import { PUBLIC_PATHS } from "../lib/public-routes";

test("the landing headline is in the server HTML", async ({ request }) => {
  const response = await request.get("/");
  expect(response.status()).toBe(200);
  const html = await response.text();
  expect(html).toContain("<h1");
  expect(html).toContain("Your Race,");
  expect(html).toContain("Your Plan,");
  expect(html).toContain("Your Result");
  expect(html).toContain(`"headline":"${LANDING_HEADLINE}"`);
  expect(html).toContain('name="twitter:card" content="summary_large_image"');
  expect(html).toContain('property="og:image"');
});

test("every public page has a description, a canonical, and JSON-LD", async ({ request }) => {
  for (const path of PUBLIC_PATHS) {
    const response = await request.get(path);
    expect(response.status(), path).toBe(200);
    const html = await response.text();
    const page = PUBLIC_PAGE[path];
    expect(html, path).toContain(`content="${page.description}"`);
    expect(html, path).toContain(`rel="canonical" href="${canonicalUrl(path)}"`);
    expect(html, path).toContain("application/ld+json");
    expect(html, path).not.toContain('"readiness"');
    expect(html, path).not.toContain('"probability"');
    if (
      path === "/create-account/thanks" ||
      path === "/forgot-password" ||
      path === "/reset-password" ||
      path === "/update-password" ||
      path === "/confirm" ||
      path === "/unsubscribe"
    ) {
      expect(html, path).toMatch(/name="robots" content="noindex,\s*nofollow"/);
    }
  }

  const home = await (await request.get("/home")).text();
  expect(home).not.toContain('rel="canonical" href="https://www.riorunning.com/home"');
});
