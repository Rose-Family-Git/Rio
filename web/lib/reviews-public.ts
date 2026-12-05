import { timingSafeEqual } from "node:crypto";

/** Public reviews. The page renders this on the server. Rules only. No model. */

export const REVIEW_PAGE_SIZE = 20;

export const EMPTY_REVIEWS = "No reviews yet.";

export const REVIEWS_UNAVAILABLE = "Reviews could not be loaded.";

export const REVIEWS_PAGE_EMPTY = "No reviews on this page.";

/** RV8. The reply under a review uses this label and no other. */
export const REPLY_LABEL = "Reply from the owner";

/** RV8. The founder's own review shows this chip. */
export const FOUNDER_CHIP = "Founder";

const REPLY_LINK = /(https?:\/\/|www\.)|(?:[a-z0-9-]+\.)+(?:com|net|org|io|co|app)\b/i;

export const REVIEW_SORTS = [
  { id: "newest", label: "Newest" },
  { id: "oldest", label: "Oldest" },
  { id: "fastest", label: "Fastest 800" },
  { id: "slowest", label: "Slowest 800" },
] as const;

export type ReviewSort = (typeof REVIEW_SORTS)[number]["id"];

export type PublicReply = {
  body: string;
  label: typeof REPLY_LABEL;
};

export type PublicReview = {
  username: string;
  body: string;
  createdAt: string;
  pr: string;
  founder: boolean;
  reply: PublicReply | null;
};

export type PublicList = {
  closed: false;
  unavailable: boolean;
  reviews: PublicReview[];
  total: number;
  page: number;
  sort: ReviewSort;
};

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"] as const;

/** REVIEWS_ENABLED. Unset means on. 0, false, or off turn the public page off. */
export function reviewsEnabled(raw: string | undefined = process.env.REVIEWS_ENABLED): boolean {
  if (typeof raw !== "string") return true;
  const text = raw.trim().toLowerCase();
  if (!text) return true;
  return text !== "0" && text !== "false" && text !== "off";
}

export function reviewSort(value: string | string[] | undefined): ReviewSort {
  const raw = Array.isArray(value) ? value[0] : value;
  if (raw === "oldest" || raw === "fastest" || raw === "slowest" || raw === "newest") return raw;
  return "newest";
}

export function reviewPage(value: string | string[] | undefined): number {
  const raw = Array.isArray(value) ? value[0] : value;
  if (!raw || !/^[0-9]+$/.test(raw)) return 1;
  const number = Number(raw);
  if (!Number.isInteger(number) || number < 1) return 1;
  if (number > 10000) return 10000;
  return number;
}

/** A normal link. Newest on page 1 has no query, so the sort works with no script. */
export function reviewHref(sort: ReviewSort, page = 1): string {
  const params = new URLSearchParams();
  if (sort !== "newest") params.set("sort", sort);
  if (page > 1) params.set("page", String(page));
  const text = params.toString();
  return text ? `/reviews?${text}` : "/reviews";
}

export function reviewDate(iso: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  if (!match) return "";
  const month = Number(match[2]);
  const day = Number(match[3]);
  if (month < 1 || month > 12 || day < 1 || day > 31) return "";
  return `${day} ${MONTHS[month - 1]} ${match[1]}`;
}

export function reviewCount(total: number): string {
  return total === 1 ? "1 review" : `${total} reviews`;
}

/** The landing section stays off the page until this many published reviews. */
export const LANDING_REVIEW_MIN = 5;

/** How many of those reviews the landing section shows. */
export const LANDING_REVIEW_SHOW = 5;

/** Cache tag for the landing section. POST /revalidate-reviews drops it. */
export const REVIEWS_LANDING_TAG = "reviews-landing";

/** Header the API sends. The value is REVIEWS_REVALIDATE_SECRET. */
export const REVALIDATE_HEADER = "x-revalidate-secret";

/**
 * Reviews for the landing section.
 * Below 5 published reviews, and a failed or closed read, this is null.
 * At 5 or more, it is the first reviews on the page, at most 5.
 */
export function landingReviews(loaded: PublicList | { closed: true }): PublicReview[] | null {
  if (loaded.closed || loaded.unavailable) return null;
  if (loaded.total < LANDING_REVIEW_MIN) return null;
  const rows = loaded.reviews.slice(0, LANDING_REVIEW_SHOW);
  if (rows.length === 0) return null;
  return rows;
}

/** missing: the server secret is unset. refused: the header does not match. */
export function authorizeRevalidate(header: string | null, expected: string): "missing" | "refused" | "ok" {
  const secret = expected.trim();
  if (!secret) return "missing";
  const got = (header ?? "").trim();
  if (!sameSecret(got, secret)) return "refused";
  return "ok";
}

function sameSecret(got: string, expected: string): boolean {
  const left = Buffer.from(got);
  const right = Buffer.from(expected);
  if (left.length === 0 || left.length !== right.length) return false;
  return timingSafeEqual(left, right);
}

/** Drop a held row, a row with no username, and anything that is not public text. */
export function visibleReview(row: unknown): PublicReview | null {
  if (!row || typeof row !== "object") return null;
  const record = row as Record<string, unknown>;
  const reason = record.reason_code;
  if (typeof reason === "string" && reason && reason !== "published") return null;
  const username = typeof record.username === "string" ? record.username.trim() : "";
  const body = typeof record.body === "string" ? record.body.trim() : "";
  if (!username || !body || username.includes("@")) return null;
  const createdAt = typeof record.created_at === "string" ? record.created_at : "";
  const pr = typeof record.pr === "string" ? record.pr.trim() : "";
  return { username, body, createdAt, pr, founder: record.founder === true, reply: visibleReply(record.reply) };
}

/** A reply under its review. The label has to be exact, and the text cannot be a link. */
function visibleReply(value: unknown): PublicReview["reply"] {
  if (!value || typeof value !== "object") return null;
  const record = value as Record<string, unknown>;
  if (record.label !== REPLY_LABEL) return null;
  const body = typeof record.body === "string" ? record.body.trim() : "";
  if (!body || REPLY_LINK.test(body)) return null;
  return { body, label: REPLY_LABEL };
}

/** The first 20 stay in the document. Later rows wait for another page. */
export function shownReviews(rows: PublicReview[]): PublicReview[] {
  return rows.slice(0, REVIEW_PAGE_SIZE);
}

export function parsePublicList(body: unknown, sort: ReviewSort, page: number): PublicList | null {
  if (!body || typeof body !== "object" || Array.isArray(body)) return null;
  const record = body as Record<string, unknown>;
  if (!Array.isArray(record.reviews)) return null;
  const visible = record.reviews.map(visibleReview).filter((row): row is PublicReview => row !== null);
  const total = typeof record.total === "number" && Number.isFinite(record.total) && record.total >= 0 ? Math.floor(record.total) : visible.length;
  return {
    closed: false,
    unavailable: false,
    reviews: shownReviews(visible),
    total,
    page,
    sort,
  };
}

function apiRoot(): string | null {
  const raw = (process.env.NEXT_PUBLIC_RIO_API_URL || "http://localhost:8000").trim().replace(/\/$/, "");
  if (raw.startsWith("http://") || raw.startsWith("https://")) return raw;
  const origin = (process.env.RIO_API_ORIGIN || "").trim().replace(/\/$/, "");
  if (origin.startsWith("http://") || origin.startsWith("https://")) return origin;
  return null;
}

export function reviewsReadUrl(sort: ReviewSort, page: number): string | null {
  const root = apiRoot();
  if (!root) return null;
  const params = new URLSearchParams({ sort, page: String(page) });
  return `${root}/reviews?${params}`;
}

function emptyList(sort: ReviewSort, page: number, unavailable: boolean): PublicList {
  return { closed: false, unavailable, reviews: [], total: 0, page, sort };
}

/** The public list. A closed flag is a missing page. A failed read is not an empty list. */
export async function loadPublicReviews(
  sort: ReviewSort,
  page: number,
  timeoutMs = 8000,
): Promise<PublicList | { closed: true }> {
  if (!reviewsEnabled()) return { closed: true };
  const url = reviewsReadUrl(sort, page);
  if (!url) return emptyList(sort, page, true);
  try {
    const response = await fetch(url, {
      cache: "no-store",
      headers: { Accept: "application/json" },
      signal: AbortSignal.timeout(timeoutMs),
    });
    if (response.status === 404) {
      const body = (await response.json().catch(() => null)) as { reason_code?: string } | null;
      if (body?.reason_code === "reviews_disabled") return { closed: true };
      return emptyList(sort, page, true);
    }
    if (!response.ok) return emptyList(sort, page, true);
    const parsed = parsePublicList(await response.json(), sort, page);
    return parsed ?? emptyList(sort, page, true);
  } catch {
    return emptyList(sort, page, true);
  }
}
