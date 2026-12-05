/** Response headers for HTML and static files.

The policy is enforced. Google Identity Services needs accounts.google.com
for its script, stylesheet, iframe, and connect endpoints (the hosts in
Google's own CSP guide). Google Analytics 4, after the visitor accepts,
needs www.googletagmanager.com plus the collect hosts in Google's no-ads
list. Ads hosts (doubleclick, googlesyndication, googleadservices) stay
out. Site fonts are self-hosted, so fonts.gstatic.com stays out.
The library focus clip is a same-origin file. `media-src 'self'`
allows that clip and no other host. Violations POST to `/csp-report`
and the body is discarded.

`frame-ancestors` is in the same policy, with `X-Frame-Options` for older
browsers.

`Access-Control-Allow-Origin: *` is not set in this repo. FastAPI allows
one configured origin. Vercel's CDN adds `*` on prerendered HTML and on
files in `public/`. These headers replace that on every path except
`/api`, so the proxied API keeps its own allowlist.
*/

export const SITE_ORIGIN = "https://www.riorunning.com";

export const CSP_REPORT_PATH = "/csp-report";

function contentSecurityPolicy(dev: boolean): string {
  const script = ["'self'", "'unsafe-inline'", "https://vercel.live", "https://accounts.google.com", "https://www.googletagmanager.com"];
  const connect = [
    "'self'",
    "https://rio-api.onrender.com",
    "https://vercel.live",
    "https://accounts.google.com",
    "https://www.googletagmanager.com",
    "https://www.google-analytics.com",
    "https://*.google-analytics.com",
    "https://analytics.google.com",
    "https://*.analytics.google.com",
    "https://www.google.com",
  ];
  const img = ["'self'", "data:", "blob:", "https://www.googletagmanager.com", "https://www.google-analytics.com", "https://*.google-analytics.com"];
  // Next dev rebuilds with eval, and Playwright talks to the API on port 8000.
  if (dev) {
    script.push("'unsafe-eval'");
    connect.push("http://localhost:8000", "http://127.0.0.1:8000");
  }
  return [
    "default-src 'self'",
    "base-uri 'self'",
    "object-src 'none'",
    "frame-ancestors 'none'",
    `script-src ${script.join(" ")}`,
    "style-src 'self' 'unsafe-inline' https://accounts.google.com",
    `img-src ${img.join(" ")}`,
    "font-src 'self'",
    "media-src 'self'",
    `connect-src ${connect.join(" ")}`,
    "frame-src https://vercel.live https://accounts.google.com",
    "form-action 'self'",
    `report-uri ${CSP_REPORT_PATH}`,
    "report-to csp",
  ].join("; ");
}

const CONTENT_SECURITY_POLICY = contentSecurityPolicy(false);

export const DOCUMENT_SECURITY_HEADERS: { key: string; value: string }[] = [
  { key: "Content-Security-Policy", value: CONTENT_SECURITY_POLICY },
  { key: "Reporting-Endpoints", value: `csp="${CSP_REPORT_PATH}"` },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=(), usb=()" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Access-Control-Allow-Origin", value: SITE_ORIGIN },
];

/** Pages and public files. `/api` is the FastAPI proxy and is left alone.

Development adds eval and the local API port. Production does not.
*/
export function documentSecurityRoutes(
  dev = process.env.NODE_ENV !== "production",
): { source: string; headers: { key: string; value: string }[] }[] {
  const headers = dev
    ? DOCUMENT_SECURITY_HEADERS.map((item) =>
        item.key === "Content-Security-Policy" ? { key: item.key, value: contentSecurityPolicy(true) } : item,
      )
    : DOCUMENT_SECURITY_HEADERS;
  return [
    { source: "/", headers },
    { source: "/:path((?!api$).*)", headers },
  ];
}
