import assert from "node:assert/strict";
import test from "node:test";
import { PRIVACY, TERMS } from "./legal-copy.ts";
import { LIVE_ORIGIN } from "./old-host.ts";
import { PUBLIC_PATHS } from "./public-routes.ts";
import {
  INDEXABLE_PATHS,
  LANDING_HEADLINE,
  NOINDEX_PUBLIC_PATHS,
  PUBLIC_PAGE,
  canonicalUrl,
  publicJsonLd,
  publicMetadata,
  serializeJsonLd,
  sitemapEntries,
} from "./public-meta.ts";

const BANNED = new Set(["score", "probability", "readiness"]);

function keysOf(value: unknown, found: string[] = []): string[] {
  if (!value || typeof value !== "object") return found;
  for (const [key, child] of Object.entries(value)) {
    found.push(key);
    keysOf(child, found);
  }
  return found;
}

test("every public page has its own description and canonical", () => {
  assert.deepEqual(Object.keys(PUBLIC_PAGE), [...PUBLIC_PATHS]);
  const descriptions = new Set<string>();
  for (const path of PUBLIC_PATHS) {
    const page = PUBLIC_PAGE[path];
    assert.ok(page.title.endsWith("RIO") || page.title.includes("RIO"));
    assert.ok(page.description.length >= 40, path);
    assert.ok(page.description.length <= 160, `${path} ${page.description.length}`);
    descriptions.add(page.description);
    const url = canonicalUrl(path);
    assert.ok(url.startsWith(LIVE_ORIGIN));
    assert.equal(url.includes("?"), false);
    if (path === "/") assert.equal(url, LIVE_ORIGIN);
    else assert.equal(url, `${LIVE_ORIGIN}${path}`);
  }
  assert.equal(descriptions.size, PUBLIC_PATHS.length);
  assert.equal(PUBLIC_PAGE["/privacy"].description, PRIVACY.description);
  assert.equal(PUBLIC_PAGE["/terms"].description, TERMS.description);
});

test("the sitemap lists each indexable public canonical once", () => {
  const entries = sitemapEntries();
  assert.deepEqual(
    [...INDEXABLE_PATHS],
    ["/", "/about", "/reviews", "/sign-in", "/create-account", "/privacy", "/terms", "/tools/800", "/for-coaches"],
  );
  assert.deepEqual(
    entries.map((entry) => entry.url),
    INDEXABLE_PATHS.map((path) => canonicalUrl(path)),
  );
  assert.equal(entries[0]?.changeFrequency, "weekly");
  assert.equal(entries[0]?.priority, 1);
  assert.ok(entries.slice(1).every((entry) => entry.changeFrequency === "monthly" && entry.priority === 0.5));
  assert.equal(entries.some((entry) => entry.url.includes("/home")), false);
  for (const path of NOINDEX_PUBLIC_PATHS) {
    assert.equal(
      entries.some((entry) => entry.url === canonicalUrl(path)),
      false,
      path,
    );
  }
});

test("auth and utility pages are noindex and stay out of the sitemap", () => {
  for (const path of NOINDEX_PUBLIC_PATHS) {
    assert.deepEqual(publicMetadata(path).robots, { index: false, follow: false });
  }
  for (const path of INDEXABLE_PATHS) {
    assert.deepEqual(publicMetadata(path).robots, { index: true, follow: true });
  }
});

test("JSON-LD names the site, the page, and the landing headline", () => {
  for (const path of PUBLIC_PATHS) {
    const data = publicJsonLd(path);
    const serialized = serializeJsonLd(data);
    assert.equal(serialized.includes("<"), false);
    assert.equal(keysOf(data).some((key) => BANNED.has(key)), false);
    const graph = data["@graph"];
    assert.equal(graph[0]?.["@type"], "WebSite");
    assert.equal(graph[1]?.["@type"], "WebPage");
    assert.equal(graph[1]?.description, PUBLIC_PAGE[path].description);
    assert.equal(graph[1]?.url, canonicalUrl(path));
    if (path === "/") assert.equal(graph[1]?.headline, LANDING_HEADLINE);
    else assert.equal("headline" in graph[1]!, false);
  }
});
