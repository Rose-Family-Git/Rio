/** Settings calls for the Intervals panel. Tokens stay on the server. */

import { ApiError, API_TIMEOUT_MS, apiBase, previewing } from "./api";
import type { IntervalsProbe } from "./activity-source.ts";
import {
  CONNECT_FAIL,
  DISCONNECT_FAIL,
  type ConnectSnapshot,
  type TestSyncResult,
  connectedFlag,
  connectSnapshot,
  connectTarget,
  detailOf,
  intervalsMessage,
  readIntervalsStatus,
  readTestSync,
} from "./intervals-status.ts";

export { connectSnapshot, connectTarget, intervalsMessage, readIntervalsStatus, readTestSync } from "./intervals-status.ts";

async function readJson(response: Response): Promise<unknown> {
  const text = await response.text();
  if (!text) return null;
  try {
    return JSON.parse(text) as unknown;
  } catch {
    return null;
  }
}

async function send(path: string, method: "GET" | "POST"): Promise<{ status: number; body: unknown }> {
  let response: Response;
  try {
    response = await fetch(`${apiBase()}${path}`, {
      method,
      credentials: "include",
      cache: "no-store",
      signal: AbortSignal.timeout(API_TIMEOUT_MS),
      headers: {
        ...(method === "POST" ? { "Content-Type": "application/json" } : {}),
        ...(method === "POST" && previewing() ? { "X-RIO-Preview": "test" } : {}),
      },
      ...(method === "POST" ? { body: "{}" } : {}),
    });
  } catch {
    return { status: 0, body: null };
  }
  return { status: response.status, body: await readJson(response) };
}

export async function intervalsProbe(): Promise<IntervalsProbe> {
  const result = await send("/intervals/status", "GET");
  return readIntervalsStatus(result.status, result.body);
}

export async function intervalsPoll(): Promise<{ status: number; body: unknown }> {
  return send("/intervals/status", "GET");
}

export async function intervalsSnapshot(): Promise<ConnectSnapshot> {
  const result = await intervalsPoll();
  return connectSnapshot(result.status, result.body);
}

export async function intervalsTestSync(): Promise<TestSyncResult> {
  const result = await send("/intervals/test-sync", "POST");
  return readTestSync(result.status, result.body);
}

export async function intervalsConnect(): Promise<string> {
  const result = await send("/intervals/connect", "GET");
  if (result.status === 0) throw new ApiError(0, "The server could not be reached.");
  const url = connectTarget(result.body);
  if (result.status === 200 && url) return url;
  throw new ApiError(result.status || 400, intervalsMessage(detailOf(result.body), CONNECT_FAIL));
}

export async function intervalsDisconnect(): Promise<boolean> {
  const result = await send("/intervals/disconnect", "POST");
  if (result.status === 200) return connectedFlag(result.body);
  if (result.status === 0) throw new ApiError(0, "The server could not be reached.");
  throw new ApiError(result.status, intervalsMessage(detailOf(result.body), DISCONNECT_FAIL));
}
