import type { Metadata } from "next";
import Script from "next/script";
import { Suspense, type ReactNode } from "react";
import { AnalyticsConsent } from "@/components/AnalyticsConsent";
import { OldHomeNote } from "@/components/OldHomeNote";
import { ThemeSync } from "@/components/ThemeSync";
import { AuthProvider } from "@/lib/auth";
import { reviewsEnabled } from "@/lib/flags";
import { ReviewsFlagProvider } from "@/lib/reviews-flag";
import { LIVE_ORIGIN } from "@/lib/old-host";
import { SITE_DESCRIPTION } from "@/lib/product-message";
import { SITE_TITLE } from "@/lib/public-meta";
import { VISIT_BOOT } from "@/lib/sign-in-loading";
import { THEME_BOOT } from "@/lib/theme";
import "./globals.css";
import "./enhance.css";
import "./vis-07.css";
import "./vis-09.css";
import "./ux-03.css";
import "./phone-fixes.css";

const description = SITE_DESCRIPTION;

/** Same-origin `/api` only. A laptop talks to localhost and does not ping Render. */
function wakeTarget(): string | null {
  const raw = (process.env.NEXT_PUBLIC_RIO_API_URL || "").trim().replace(/\/$/, "");
  if (!raw.startsWith("/")) return null;
  return `${raw}/health`;
}

export const metadata: Metadata = {
  metadataBase: new URL(LIVE_ORIGIN),
  title: SITE_TITLE,
  description,
  openGraph: {
    title: SITE_TITLE,
    description,
    siteName: "RIO",
    type: "website",
    locale: "en_US",
    images: [{ url: "/og.png", width: 1200, height: 630, alt: SITE_TITLE }],
  },
  twitter: {
    card: "summary_large_image",
    title: SITE_TITLE,
    description,
    images: ["/og.png"],
  },
  icons: {
    icon: [
      { url: "/favicon.ico", sizes: "any" },
      { url: "/favicon.svg", type: "image/svg+xml" },
    ],
    apple: [{ url: "/apple-touch-icon.png", sizes: "180x180" }],
  },
};

export default function RootLayout({ children }: { children: ReactNode }) {
  const wake = wakeTarget();
  const reviewsOn = reviewsEnabled();
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_BOOT }} />
        <script dangerouslySetInnerHTML={{ __html: VISIT_BOOT }} />
        <link rel="preload" href="/fonts/manrope-latin-400-normal.woff2" as="font" type="font/woff2" crossOrigin="anonymous" />
        <link rel="preload" href="/fonts/manrope-latin-800-normal.woff2" as="font" type="font/woff2" crossOrigin="anonymous" />
      </head>
      <body>
        {wake ? (
          <Script id="rio-wake" strategy="beforeInteractive">
            {`fetch(${JSON.stringify(wake)},{cache:"no-store",credentials:"omit",signal:AbortSignal.timeout(8000)}).then(function(r){return r.text()}).catch(function(){})`}
          </Script>
        ) : null}
        <Suspense fallback={null}>
          <OldHomeNote />
        </Suspense>
        <ReviewsFlagProvider enabled={reviewsOn}>
          <AuthProvider>
            <ThemeSync />
            {children}
          </AuthProvider>
        </ReviewsFlagProvider>
        <AnalyticsConsent />
      </body>
    </html>
  );
}
