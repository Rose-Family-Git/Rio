/** Pure Intervals status reads. A token is never copied out of a body. */

import { INTERVALS_CONNECTED, type IntervalsProbe } from "./activity-source.ts";

export type HubStatus = IntervalsProbe & { stravaOnly?: boolean; warning?: string };

export type ConnectSync = "connecting" | "syncing" | "synced" | "paused" | "error";

export type ConnectPhase = "closed" | ConnectSync | "disconnected" | "connected";

export type ConnectSnapshot = HubStatus & {
  sync?: ConnectSync;
  lastSync?: string;
  wait?: number;
};

export type TestSyncResult = { ok: true } | { ok: false; wait: number; detail: string };

export const CONNECT_FAIL = "Intervals.icu could not be connected.";
export const DISCONNECT_FAIL = "Intervals.icu could not be disconnected.";
const SAVED_FAIL = "Intervals.icu could not be saved.";

export const LINE_NOT_CONNECTED = "Intervals.icu is not connected.";
export const LINE_CONNECTING = "Connecting.";
export const LINE_SYNCING = "Syncing.";
export const LINE_BUSY = "Intervals.icu is busy.";
export const LINE_DOWN = "Intervals.icu could not be reached.";
export const LINE_SPENT = "Intervals.icu daily budget is spent.";
export const TEST_SYNC_LABEL = "Test sync";

export const POLL_FAST_MS = 5000;
export const POLL_SLOW_MS = 15000;
export const STATUS_FADE_MS = 200;

const STAMP = /^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2}):\d{2}\+00:00$/;
const SYNCS = new Set<ConnectSync>(["connecting", "syncing", "synced", "paused", "error"]);

/** Shown when the hub's runs are Strava stubs. The closed guard never reaches this. */
export const STRAVA_ONLY_WARNING =
  "Your watch sends runs to Strava, and Strava sends them to Intervals.icu. Rio does not get those runs.";

const KNOWN = new Set([
  CONNECT_FAIL,
  DISCONNECT_FAIL,
  SAVED_FAIL,
  "Intervals.icu is already connected.",
  LINE_NOT_CONNECTED,
  "Intervals.icu connect was cancelled.",
  "Intervals.icu connect expired.",
  LINE_BUSY,
  LINE_DOWN,
  LINE_SPENT,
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

/** Status plus the sync fact. 404 and a dead session stay the closed guard. */
export function connectSnapshot(status: number, body: unknown): ConnectSnapshot {
  const base = readIntervalsStatus(status, body);
  if (!base.configured || status !== 200) return base;
  const extra = syncOf(body);
  if (!extra) return base;
  return { ...base, ...extra };
}

/** A failed poll keeps the last line. A 404 clears it. */
export function applyPoll(previous: ConnectSnapshot, status: number, body: unknown): ConnectSnapshot {
  if (status === 0) return previous;
  return connectSnapshot(status, body);
}

export function pollPhase(snapshot: ConnectSnapshot, connecting: boolean): ConnectPhase {
  if (!snapshot.configured) return "closed";
  if (connecting || snapshot.sync === "connecting") return "connecting";
  if (snapshot.sync === "error") return "error";
  if (snapshot.sync === "paused") return "paused";
  if (snapshot.sync === "syncing") return "syncing";
  if (!snapshot.connected) return "disconnected";
  if (snapshot.sync === "synced") return "synced";
  return "connected";
}

/** 5s while work is in flight, then 15s once, then stop. Hidden and closed stop. */
export function nextPollMs(phase: ConnectPhase, steadyPolls: number, hidden: boolean): number | null {
  if (hidden || phase === "closed") return null;
  if (phase === "syncing" || phase === "connecting") return POLL_FAST_MS;
  if (steadyPolls >= 1) return null;
  return POLL_SLOW_MS;
}

export function syncedLine(stamp: string): string {
  const match = STAMP.exec(stamp);
  if (!match) return INTERVALS_CONNECTED;
  return `Synced ${match[1]} ${match[2]} UTC.`;
}

export function statusLine(view: {
  configured: boolean;
  connected: boolean;
  connecting: boolean;
  sync?: ConnectSync;
  lastSync?: string;
  problem: string;
}): string {
  if (!view.configured) return "";
  if (view.connecting || view.sync === "connecting") return LINE_CONNECTING;
  if (view.sync === "paused") return LINE_BUSY;
  if (view.sync === "error" || view.problem) return view.problem || LINE_DOWN;
  if (view.sync === "syncing") return LINE_SYNCING;
  if (!view.connected) return LINE_NOT_CONNECTED;
  return view.sync === "synced" && view.lastSync ? syncedLine(view.lastSync) : INTERVALS_CONNECTED;
}

export function fadeMs(reduced: boolean): number {
  return reduced ? 0 : STATUS_FADE_MS;
}

export function testSyncLabel(wait: number): string {
  if (!Number.isInteger(wait) || wait < 1) return TEST_SYNC_LABEL;
  return `Try again in ${wait}s`;
}

/** The button wait, or a known sentence. A token in the body is not copied. */
export function readTestSync(status: number, body: unknown): TestSyncResult {
  const wait = waitOf(body);
  if (wait > 0) return { ok: false, wait, detail: "" };
  if (status === 200 && body && typeof body === "object" && (body as { ok?: unknown }).ok === true) {
    return { ok: true };
  }
  return { ok: false, wait: 0, detail: intervalsMessage(detailOf(body), LINE_DOWN) };
}

function waitOf(body: unknown): number {
  if (!body || typeof body !== "object" || !("wait" in body)) return 0;
  const wait = (body as { wait?: unknown }).wait;
  if (typeof wait !== "number" || !Number.isInteger(wait) || wait < 1 || wait > 60) return 0;
  return wait;
}

function syncOf(body: unknown): { sync: ConnectSync; lastSync?: string; wait?: number; problem?: string } | null {
  if (!body || typeof body !== "object" || !("sync" in body)) return null;
  const sync = (body as { sync?: unknown }).sync;
  if (typeof sync !== "string" || !SYNCS.has(sync as ConnectSync)) return null;
  const extra: { sync: ConnectSync; lastSync?: string; wait?: number; problem?: string } = { sync: sync as ConnectSync };
  if (sync === "synced") {
    const last = (body as { last_sync?: unknown }).last_sync;
    if (typeof last === "string" && STAMP.test(last)) extra.lastSync = last;
  }
  if (sync === "paused" || sync === "error") {
    const wait = waitOf(body);
    if (wait) extra.wait = wait;
  }
  if (sync === "error") extra.problem = intervalsMessage(detailOf(body), LINE_DOWN);
  return extra;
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
