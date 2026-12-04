/** Google Analytics 4, only after this browser accepts.

`NEXT_PUBLIC_GA_ID` is the public measurement id. It is not a secret.
Unset, or any value that is not `G-` plus letters and digits, loads nothing.
Decline stores the choice and loads nothing. Accept is the only path that
inserts the Google tag. No athlete id, email, or health field is sent.
*/

export const ANALYTICS_STORAGE_KEY = "rio-analytics";

export const ANALYTICS_PRIVACY_SENTENCE =
  "A banner asks whether this browser may load Google Analytics 4. The choice is stored in localStorage under the key rio-analytics. Accept loads the Google tag from https://www.googletagmanager.com, and that script sends page views to Google Analytics. Google may set its own cookies after you accept. Decline stores that choice and loads no analytics script, sets no analytics cookie, and sends nothing to Google. No advertising script is loaded either way. Clear local data removes the stored choice, and the banner asks again. When no measurement id is configured, the banner stays hidden and no analytics script loads.";

const MEASUREMENT_ID = /^G-[A-Z0-9]{4,32}$/;

export type AnalyticsChoice = "accepted" | "declined";

/** The public measurement id, or "" when the site should load no tag. */
export function measurementId(raw: string | undefined = process.env.NEXT_PUBLIC_GA_ID): string {
  const text = (raw ?? "").trim();
  return MEASUREMENT_ID.test(text) ? text : "";
}

export function readAnalyticsChoice(storage: Pick<Storage, "getItem"> | null): AnalyticsChoice | null {
  if (!storage) return null;
  try {
    const value = storage.getItem(ANALYTICS_STORAGE_KEY);
    return value === "accepted" || value === "declined" ? value : null;
  } catch {
    return null;
  }
}

/** False when the browser refused the write. The tag stays unloaded then. */
export function storeAnalyticsChoice(storage: Pick<Storage, "setItem">, choice: AnalyticsChoice): boolean {
  try {
    storage.setItem(ANALYTICS_STORAGE_KEY, choice);
    return true;
  } catch {
    return false;
  }
}

/** Accept plus a real measurement id. Decline, no choice, and a bad id load nothing. */
export function shouldLoadAnalytics(choice: AnalyticsChoice | null, id: string): boolean {
  return choice === "accepted" && measurementId(id) !== "";
}

export type GtagBoot = {
  src: string;
  queue: unknown[][];
};

/** The queued commands and the one script URL. Null unless the id is a measurement id. */
export function gtagBoot(id: string): GtagBoot | null {
  const clean = measurementId(id);
  if (!clean) return null;
  return {
    src: `https://www.googletagmanager.com/gtag/js?id=${clean}`,
    queue: [
      ["js", new Date()],
      [
        "consent",
        "default",
        {
          analytics_storage: "granted",
          ad_storage: "denied",
          ad_user_data: "denied",
          ad_personalization: "denied",
        },
      ],
      [
        "config",
        clean,
        {
          allow_google_signals: false,
          allow_ad_personalization_signals: false,
        },
      ],
    ],
  };
}

const started = new Set<string>();

/** Insert the Google tag once. No request happens until this runs. */
export function loadGtag(id: string): boolean {
  const boot = gtagBoot(id);
  if (!boot || typeof document === "undefined") return false;
  const clean = measurementId(id);
  if (started.has(clean)) return true;
  if (document.querySelector(`script[data-rio-gtag="${clean}"]`)) {
    started.add(clean);
    return true;
  }
  const view = window as Window & { dataLayer?: unknown[][] };
  view.dataLayer = view.dataLayer || [];
  for (const item of boot.queue) view.dataLayer.push(item);
  const script = document.createElement("script");
  script.async = true;
  script.src = boot.src;
  script.dataset.rioGtag = clean;
  document.head.appendChild(script);
  started.add(clean);
  return true;
}
