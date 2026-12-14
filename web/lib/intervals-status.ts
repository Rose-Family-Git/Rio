/** Pure Intervals status reads. A token is never copied out of a body. */

import type { IntervalsProbe } from "./activity-source.ts";

export const CONNECT_FAIL = "Intervals.icu could not be connected.";
export const DISCONNECT_FAIL = "Intervals.icu could not be disconnected.";
const SAVED_FAIL = "Intervals.icu could not be saved.";

const KNOWN = new Set([
  CONNECT_FAIL,
  DISCONNECT_FAIL,
  SAVED_FAIL,
  "Intervals.icu is already connected.",
  "Intervals.icu is not connected.",
  "Intervals.icu connect was cancelled.",
  "Intervals.icu connect expired.",
  "Sign in again.",
  "The server could not be reached.",
  "Not Found",
]);

const URL_BANS = ["access_token", "refresh_token", "code_verifier", "client_secret"];

export function intervalsMessage(message: string, fallback: string): string {
  return KNOWN.has(message) ? message : fallback;
}

export function detailOf(body: unknown): string {
  if (!body || typeof body !== "object" || !("detail" in body)) return "";
  const detail = (body as { detail?: unknown }).detail;
  return typeof detail === "string" ? detail : "";
}

export function connectedFlag(body: unknown): boolean {
  if (!body || typeof body !== "object" || !("connected" in body)) return false;
  return (body as { connected?: unknown }).connected === true;
}

/** Status, and nothing else. 404 and a dead session stay the closed guard. */
export function readIntervalsStatus(status: number, body: unknown): IntervalsProbe {
  if (status === 404 || status === 401 || status === 0) return { configured: false };
  if (status !== 200) {
    return { configured: true, connected: false, problem: intervalsMessage(detailOf(body), SAVED_FAIL) };
  }
  return { configured: true, connected: connectedFlag(body), problem: "" };
}

/** An authorize URL, or empty when the body is not one. A token in the URL is refused. */
export function connectTarget(body: unknown): string {
  if (!body || typeof body !== "object" || !("url" in body)) return "";
  const url = (body as { url?: unknown }).url;
  if (typeof url !== "string" || !url.startsWith("https://")) return "";
  const lowered = url.toLowerCase();
  if (URL_BANS.some((ban) => lowered.includes(ban))) return "";
  return url;
}
