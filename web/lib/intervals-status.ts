/** Pure Intervals status reads. A token is never copied out of a body. */

import type { IntervalsProbe } from "./activity-source.ts";

export type HubStatus = IntervalsProbe & { stravaOnly?: boolean; warning?: string };

export const CONNECT_FAIL = "Intervals.icu could not be connected.";
export const DISCONNECT_FAIL = "Intervals.icu could not be disconnected.";
const SAVED_FAIL = "Intervals.icu could not be saved.";

/** Shown when the hub's runs are Strava stubs. The closed guard never reaches this. */
export const STRAVA_ONLY_WARNING =
  "Your watch sends runs to Strava, and Strava sends them to Intervals.icu. Rio does not get those runs.";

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

function stravaOnlyNotice(body: unknown): { stravaOnly: true; warning: string } | null {
  if (!body || typeof body !== "object" || !("strava_only" in body)) return null;
  if ((body as { strava_only?: unknown }).strava_only !== true) return null;
  return { stravaOnly: true, warning: STRAVA_ONLY_WARNING };
}

/** Status, and nothing else. 404 and a dead session stay the closed guard. */
export function readIntervalsStatus(status: number, body: unknown): HubStatus {
  if (status === 404 || status === 401 || status === 0) return { configured: false };
  if (status !== 200) {
    return { configured: true, connected: false, problem: intervalsMessage(detailOf(body), SAVED_FAIL) };
  }
  const probe: HubStatus = { configured: true, connected: connectedFlag(body), problem: "" };
  if (!probe.connected) return probe;
  const notice = stravaOnlyNotice(body);
  if (!notice) return probe;
  return { ...probe, ...notice };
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
