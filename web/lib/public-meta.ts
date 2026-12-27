import type { Metadata } from "next";
import { PRIVACY, TERMS } from "./legal-copy.ts";
import { LIVE_ORIGIN } from "./old-host.ts";
import { SITE_DESCRIPTION } from "./product-message.ts";
import { PUBLIC_PATHS } from "./public-routes.ts";

/** Public pages a crawler can index. Signed-in routes stay off this list. */

export type PublicPath = (typeof PUBLIC_PATHS)[number];

/** Auth and utility pages that stay reachable and stay out of the index. */
export const NOINDEX_PUBLIC_PATHS = [
  "/create-account/thanks",
  "/forgot-password",
  "/reset-password",
  "/update-password",
  "/confirm",
  "/unsubscribe",
] as const;

const NOINDEX_PUBLIC = new Set<string>(NOINDEX_PUBLIC_PATHS);

/** Indexable public pages. The sitemap lists only these. */
export const INDEXABLE_PATHS = PUBLIC_PATHS.filter((path) => !NOINDEX_PUBLIC.has(path));

export const SITE_TITLE = "RIO · Runner Intelligence Owned";

export { SITE_DESCRIPTION };

/** The landing h1, as one line. The page breaks it after each comma. */
export const LANDING_HEADLINE = "Your Race, Your Plan, Your Result";

export const PUBLIC_PAGE = {
  "/": {
    title: SITE_TITLE,
    description: SITE_DESCRIPTION,
  },
  "/about": {
    title: "About · RIO",
    description:
      "RIO plans an 800 m season from the times you enter and the runs you log.",
  },
  "/reviews": {
    title: "Reviews · RIO",
    description: "Read what runners wrote about RIO. Each review shows a username and a self-reported 800.",
  },
  "/sign-in": {
    title: "Log in · RIO",
    description: "Log in to RIO to open the season built from your times and your runs.",
  },
  "/create-account": {
    title: "Create account · RIO",
    description: "Create a RIO account. The plan is built from the times you enter and the runs you log.",
  },
  "/create-account/thanks": {
    title: "Thank you · RIO",
    description: "Thank you for creating a RIO account. Confirm the email we sent, then log in.",
  },
  "/forgot-password": {
    title: "Forgot password · RIO",
    description: "Ask RIO to email you a link to reset your password.",
  },
  "/reset-password": {
    title: "Reset password · RIO",
    description: "Choose a new RIO password from the link in your email.",
  },
  "/update-password": {
    title: "Update password · RIO",
    description: "Choose a new password for your RIO account.",
  },
  "/confirm": {
    title: "Confirm email · RIO",
    description: "Confirm your email address, then log in to RIO.",
  },
  "/privacy": {
    title: "Privacy policy · RIO",
    description: PRIVACY.description,
  },
  "/terms": {
    title: "Terms · RIO",
    description: TERMS.description,
  },
  "/tools/800": {
    title: "800 splits · RIO",
    description:
      "Free 800 m split table for a goal time. The race model gives 200, 400, 600, and the finish. The 400 and 600 are a rough range.",
  },
  "/for-coaches": {
    title: "For coaches · RIO",
    description: "Coach View in RIO: see athlete 800 m plans and typed results in one place. Coach access is by request.",
  },
  "/unsubscribe": {
    title: "Unsubscribe · RIO",
    description: "Turn off the RIO weekly email with one click. You can opt in again later in Settings.",
  },
} as const satisfies Record<PublicPath, { title: string; description: string }>;

/** Home has no trailing slash. Next emits that form when trailingSlash is off. */
export function canonicalUrl(path: PublicPath): string {
  return path === "/" ? LIVE_ORIGIN : `${LIVE_ORIGIN}${path}`;
}

const SHARE_IMAGE = { url: "/og.png", width: 1200, height: 630, alt: SITE_TITLE };

export function publicMetadata(path: PublicPath): Metadata {
  const page = PUBLIC_PAGE[path];
  const url = canonicalUrl(path);
  return {
    title: page.title,
    description: page.description,
    alternates: { canonical: url },
    robots: NOINDEX_PUBLIC.has(path) ? { index: false, follow: false } : { index: true, follow: true },
    openGraph: {
      title: page.title,
      description: page.description,
      url,
      siteName: "RIO",
      type: "website",
      locale: "en_US",
      images: [SHARE_IMAGE],
    },
    twitter: {
      card: "summary_large_image",
      title: page.title,
      description: page.description,
      images: ["/og.png"],
    },
  };
}

const WEBSITE_ID = `${LIVE_ORIGIN}/#website`;

/** WebSite plus one WebPage. The home page also names the landing headline. */
export function publicJsonLd(path: PublicPath) {
  const page = PUBLIC_PAGE[path];
  const url = canonicalUrl(path);
  const webPage: Record<string, unknown> = {
    "@type": "WebPage",
    "@id": `${url}#webpage`,
    url,
    name: page.title,
    description: page.description,
    isPartOf: { "@id": WEBSITE_ID },
    inLanguage: "en",
  };
  if (path === "/") webPage.headline = LANDING_HEADLINE;
  return {
    "@context": "https://schema.org",
    "@graph": [
      {
        "@type": "WebSite",
        "@id": WEBSITE_ID,
        name: "RIO",
        alternateName: "Runner Intelligence Owned",
        url: canonicalUrl("/"),
        description: PUBLIC_PAGE["/"].description,
        inLanguage: "en",
      },
      webPage,
    ],
  };
}

export function serializeJsonLd(data: unknown): string {
  return JSON.stringify(data).replace(/</g, "\\u003c");
}

export function sitemapEntries() {
  return INDEXABLE_PATHS.map((path) => ({
    url: canonicalUrl(path),
    changeFrequency: path === "/" ? ("weekly" as const) : ("monthly" as const),
    priority: path === "/" ? 1 : 0.5,
  }));
}
