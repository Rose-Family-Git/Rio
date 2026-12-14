/** The browser half of GET /intervals/callback. The code and state stay off the page. */

export const CALLBACK_PATH = "/intervals/callback";

export const COPY = {
  working: "Finishing the connection.",
  connected: "Connected.",
  cancelled: "The connection was cancelled.",
  expired: "That connection expired.",
  failed: "The connection could not be connected.",
  unsaved: "The connection could not be saved.",
  already: "This account is already connected.",
  missing: "Not Found",
  signIn: "Sign in again.",
  offline: "The server could not be reached.",
} as const;

/** Sentences from the callback route. The page shows COPY, never the raw detail. */
const FROM_API: Record<string, CallbackView> = {
  "Intervals.icu connect was cancelled.": { kind: "error", message: COPY.cancelled },
  "Intervals.icu connect expired.": { kind: "error", message: COPY.expired },
  "Intervals.icu could not be connected.": { kind: "error", message: COPY.failed },
  "Intervals.icu could not be saved.": { kind: "error", message: COPY.unsaved },
  "Intervals.icu is already connected.": { kind: "error", message: COPY.already },
  "Not Found": { kind: "missing" },
  "Sign in again.": { kind: "error", message: COPY.signIn },
};

export type CallbackQuery = {
  code: string;
  state: string;
  error: string;
};

export type CallbackView =
  | { kind: "working" }
  | { kind: "connected" }
  | { kind: "missing" }
  | { kind: "error"; message: string };

const EMPTY: CallbackQuery = { code: "", state: "", error: "" };

let held: CallbackQuery | null = null;
let releaseTimer: ReturnType<typeof setTimeout> | null = null;

function scheduleRelease(): void {
  if (releaseTimer !== null) clearTimeout(releaseTimer);
  releaseTimer = setTimeout(() => {
    held = null;
    releaseTimer = null;
  }, 0);
  if (typeof releaseTimer === "object" && releaseTimer && "unref" in releaseTimer) releaseTimer.unref();
}

export function readCallbackSearch(search: string): CallbackQuery {
  const params = new URLSearchParams(search.startsWith("?") ? search.slice(1) : search);
  return {
    code: params.get("code") ?? "",
    state: params.get("state") ?? "",
    error: params.get("error") ?? "",
  };
}

/** Keep one query across a strict-mode remount after the address bar is cleared. */
export function takeCallbackQuery(search: string): CallbackQuery {
  const query = readCallbackSearch(search);
  if (query.code || query.state || query.error) {
    held = { ...query };
    scheduleRelease();
    return { ...query };
  }
  if (held) return { ...held };
  return { ...EMPTY };
}

export function releaseCallbackQuery(): void {
  if (releaseTimer !== null) clearTimeout(releaseTimer);
  releaseTimer = null;
  held = null;
}

export function callbackRequestPath(query: CallbackQuery): string {
  const params = new URLSearchParams();
  if (query.code) params.set("code", query.code);
  if (query.state) params.set("state", query.state);
  if (query.error) params.set("error", query.error);
  const text = params.toString();
  return text ? `${CALLBACK_PATH}?${text}` : CALLBACK_PATH;
}

export function presentSuccess(body: unknown): CallbackView {
  if (body && typeof body === "object" && (body as { connected?: unknown }).connected === true) {
    return { kind: "connected" };
  }
  return { kind: "error", message: COPY.failed };
}

export function presentFailure(status: number, detail: string): CallbackView {
  if (status === 404) return { kind: "missing" };
  const known = FROM_API[detail];
  if (known) return known.kind === "missing" ? { kind: "missing" } : { ...known };
  if (status === 401) return { kind: "error", message: COPY.signIn };
  if (status === 0) return { kind: "error", message: COPY.offline };
  return { kind: "error", message: COPY.failed };
}
