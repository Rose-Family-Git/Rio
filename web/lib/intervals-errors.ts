/** Plain errors for the Home Intervals card. A token is never copied out. */

import { GUIDE_CONNECT_INTERVALS, INTERVALS_CONNECT } from "./activity-source.ts";
import { API_TIMEOUT_MS, apiBase } from "./api.ts";
import {
  CONNECT_FAIL,
  STRAVA_ONLY_WARNING,
  connectTarget,
  detailOf,
  readIntervalsStatus,
} from "./intervals-status.ts";

export const TOKEN_INVALID = "The token is no longer valid.";
export const RECONNECT_LABEL = "Reconnect";
export const PLAN_READY = "Your plan is ready.";
export const NOT_NOW_MS = 7 * 24 * 60 * 60 * 1000;
export const NOT_NOW_PREFIX = "rio-intervals-home-not-now:";

export type ErrorAction = "connect" | "reconnect" | "wait" | "hide" | "none";

export type ErrorRow = { sentence: string; action: ErrorAction };

/** INT-03, INT-05, and INT-12 sentences, plus the token line the status can say. */
export const ERROR_TABLE: readonly ErrorRow[] = [
  { sentence: "Intervals.icu connect was cancelled.", action: "connect" },
  { sentence: "Intervals.icu connect expired.", action: "connect" },
  { sentence: CONNECT_FAIL, action: "connect" },
  { sentence: "Intervals.icu could not be saved.", action: "connect" },
  { sentence: "Intervals.icu is already connected.", action: "none" },
  { sentence: "Intervals.icu is not connected.", action: "connect" },
  { sentence: "Intervals.icu could not be disconnected.", action: "none" },
  { sentence: "Intervals.icu is busy.", action: "wait" },
  { sentence: "Intervals.icu could not be reached.", action: "connect" },
  { sentence: "Intervals.icu daily budget is spent.", action: "wait" },
  { sentence: "Intervals.icu could not be called.", action: "connect" },
  { sentence: "Intervals.icu is off.", action: "hide" },
  { sentence: "The server could not be reached.", action: "connect" },
  { sentence: "Sign in again.", action: "hide" },
  { sentence: "Not Found", action: "hide" },
  { sentence: TOKEN_INVALID, action: "reconnect" },
];

const WAIT_LINE = /^Try again in ([1-9]|[1-5]\d|60)s$/;
const ACCOUNT_ID = /^[A-Za-z0-9._@+-]{1,80}$/;
const ID_BANS = ["access_token", "refresh_token", "client_secret", "code_verifier"];

export type HomeIntervalsCard =
  | { show: false }
  | {
      show: true;
      mode: "connect" | "reconnect" | "strava";
      heading: string;
      line: string;
      error: string;
      button: string;
      wait: number;
    };

export type AuthorizeResult = { ok: true; url: string } | { ok: false; error: string; wait: number };

export function errorAction(sentence: string): ErrorAction | "unknown" {
  const row = ERROR_TABLE.find((item) => item.sentence === sentence);
  if (row) return row.action;
  if (WAIT_LINE.test(sentence)) return "wait";
  return "unknown";
}

/** A known sentence stays. Anything else, including a token, becomes the connect failure. */
export function plainIntervalsError(message: string): string {
  const text = message.trim();
  if (errorAction(text) === "unknown") return CONNECT_FAIL;
  return text;
}

export function tryAgainLabel(wait: number): string {
  if (!Number.isInteger(wait) || wait < 1 || wait > 60) return "";
  return `Try again in ${wait}s`;
}

export function notNowKey(accountId: string): string {
  const id = accountId.trim();
  if (!ACCOUNT_ID.test(id)) return "";
  const lowered = id.toLowerCase();
  if (ID_BANS.some((ban) => lowered.includes(ban))) return "";
  return NOT_NOW_PREFIX + id;
}

/** True while the stored timestamp is inside the last 7 days. */
export function notNowHides(stored: string | null, now: number): boolean {
  if (!stored || !/^\d+$/.test(stored)) return false;
  const at = Number(stored);
  if (!Number.isSafeInteger(at) || now < at) return false;
  return now - at < NOT_NOW_MS;
}

export function rememberNotNow(
  storage: { setItem(key: string, value: string): void },
  accountId: string,
  now: number,
): boolean {
  const key = notNowKey(accountId);
  if (!key || !Number.isSafeInteger(now) || now < 0) return false;
  storage.setItem(key, String(now));
  return true;
}

export function readNotNow(
  storage: { getItem(key: string): string | null },
  accountId: string,
  now: number,
): boolean {
  const key = notNowKey(accountId);
  if (!key) return false;
  return notNowHides(storage.getItem(key), now);
}

/** What Home should show. A closed guard and a healthy connection show nothing. */
export function homeIntervalsCard(status: number, body: unknown, dismissed: boolean): HomeIntervalsCard {
  if (status === 404 || status === 401 || status === 0) return { show: false };
  const probe = readIntervalsStatus(status, body);
  if (!probe.configured) return { show: false };
  const detail = detailOf(body);
  const statusText = fieldText(body, "status");
  if (errorAction(detail) === "hide" || errorAction(statusText) === "hide") return { show: false };
  const invalid = errorAction(detail) === "reconnect" || errorAction(statusText) === "reconnect";
  if (probe.connected && invalid) {
    return {
      show: true,
      mode: "reconnect",
      heading: RECONNECT_LABEL,
      line: TOKEN_INVALID,
      error: "",
      button: RECONNECT_LABEL,
      wait: readWait(body),
    };
  }
  if (probe.connected && probe.stravaOnly === true && probe.warning === STRAVA_ONLY_WARNING) {
    if (dismissed) return { show: false };
    return {
      show: true,
      mode: "strava",
      heading: "",
      line: STRAVA_ONLY_WARNING,
      error: "",
      button: "",
      wait: 0,
    };
  }
  if (probe.connected) return { show: false };
  if (dismissed) return { show: false };
  const error = shownError(detail, probe.problem);
  const wait = readWait(body);
  return {
    show: true,
    mode: "connect",
    heading: PLAN_READY,
    line: GUIDE_CONNECT_INTERVALS,
    error,
    button: INTERVALS_CONNECT,
    wait,
  };
}

/** The authorize response, as a plain error or an https URL. A token in the body is dropped. */
export function authorizeResult(status: number, body: unknown): AuthorizeResult {
  if (status === 0) {
    return { ok: false, error: plainIntervalsError("The server could not be reached."), wait: 0 };
  }
  const wait = readWait(body);
  if (wait > 0) {
    const detail = detailOf(body);
    const error = errorAction(detail) === "unknown" ? plainIntervalsError("Intervals.icu is busy.") : plainIntervalsError(detail);
    return { ok: false, error, wait };
  }
  const url = connectTarget(body);
  if (status === 200 && url) return { ok: true, url };
  return { ok: false, error: plainIntervalsError(detailOf(body)), wait: 0 };
}

export async function intervalsAuthorize(kind: "connect" | "reconnect"): Promise<AuthorizeResult> {
  const path = kind === "reconnect" ? "/intervals/reconnect" : "/intervals/connect";
  const sent = await send(path);
  return authorizeResult(sent.status, sent.body);
}

async function send(path: "/intervals/connect" | "/intervals/reconnect"): Promise<{ status: number; body: unknown }> {
  let response: Response;
  try {
    response = await fetch(`${apiBase()}${path}`, {
      method: "GET",
      credentials: "include",
      cache: "no-store",
      signal: AbortSignal.timeout(API_TIMEOUT_MS),
    });
  } catch {
    return { status: 0, body: null };
  }
  const text = await response.text();
  if (!text) return { status: response.status, body: null };
  try {
    return { status: response.status, body: JSON.parse(text) as unknown };
  } catch {
    return { status: response.status, body: null };
  }
}

function shownError(detail: string, problem: string): string {
  if (errorAction(detail) === "connect" || errorAction(detail) === "wait" || errorAction(detail) === "none" || errorAction(detail) === "reconnect") {
    return detail;
  }
  if (errorAction(problem) === "connect" || errorAction(problem) === "wait" || errorAction(problem) === "none") return problem;
  return "";
}

function fieldText(body: unknown, key: string): string {
  if (!body || typeof body !== "object" || !(key in body)) return "";
  const value = (body as Record<string, unknown>)[key];
  return typeof value === "string" ? value : "";
}

function readWait(body: unknown): number {
  if (!body || typeof body !== "object" || !("wait" in body)) return 0;
  const wait = (body as { wait?: unknown }).wait;
  if (typeof wait !== "number" || !Number.isInteger(wait) || wait < 1 || wait > 60) return 0;
  return wait;
}
