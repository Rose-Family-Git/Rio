/** Settings upload. The file is posted once. The server does not keep it. */

import { ApiError, API_TIMEOUT_MS, apiBase, previewing } from "./api.ts";

export const UPLOAD_PATH = "/activities/upload";
export const SOURCE_LABEL = "Upload";
export const MAX_UPLOAD_BYTES = 4 * 1024 * 1024;

export type UploadActivity = {
  activity_id?: string;
  date?: string;
};

export type UploadReply = {
  ok: boolean;
  source_label: string;
  stored: number;
  duplicate: number;
  activities?: UploadActivity[];
};

export function uploadResultLine(stored: number, duplicate: number): string {
  if (duplicate > 0 && stored === 0) {
    return duplicate === 1
      ? "Already saved. Source: Upload."
      : `Already saved ${duplicate} duplicates. Source: Upload.`;
  }
  const saved =
    stored === 1 ? "Saved 1 run." : stored > 1 ? `Saved ${stored} runs.` : "No run was in that file.";
  if (duplicate === 1) return `${saved} 1 duplicate. Source: Upload.`;
  if (duplicate > 1) return `${saved} ${duplicate} duplicates. Source: Upload.`;
  return `${saved} Source: Upload.`;
}

export function uploadRunHref(reply: UploadReply): string {
  const rows = Array.isArray(reply.activities) ? reply.activities : [];
  for (const row of rows) {
    if (row && typeof row.date === "string" && row.date.trim()) {
      return `/session?date=${encodeURIComponent(row.date.trim())}`;
    }
  }
  return "/activity";
}

export async function uploadActivity(file: File): Promise<UploadReply> {
  if (file.size > MAX_UPLOAD_BYTES) {
    throw new ApiError(413, "activity file was too large");
  }
  let response: Response;
  try {
    response = await fetch(`${apiBase()}${UPLOAD_PATH}`, {
      method: "POST",
      credentials: "include",
      cache: "no-store",
      signal: AbortSignal.timeout(API_TIMEOUT_MS),
      headers: {
        "Content-Type": "application/octet-stream",
        "X-RIO-Filename": safeName(file.name),
        ...(previewing() ? { "X-RIO-Preview": "test" } : {}),
      },
      body: file,
    });
  } catch {
    throw new ApiError(0, "The server could not be reached.");
  }
  const body = await readJson(response);
  if (response.ok && isReply(body)) return body;
  if (response.status === 401) {
    throw new ApiError(401, detailOf(body) || "Sign in again.");
  }
  throw new ApiError(response.status || 400, detailOf(body) || "The file could not be uploaded.");
}

function safeName(name: string): string {
  const base = name.split(/[/\\]/).pop() || "file.bin";
  const text = base.replace(/[\u0000-\u001f\u007f]/g, "").slice(0, 240);
  return text || "file.bin";
}

async function readJson(response: Response): Promise<unknown> {
  const text = await response.text();
  if (!text) return null;
  try {
    return JSON.parse(text) as unknown;
  } catch {
    return null;
  }
}

function detailOf(body: unknown): string {
  if (!body || typeof body !== "object" || !("detail" in body)) return "";
  const detail = body.detail;
  return typeof detail === "string" ? detail : "";
}

function isReply(body: unknown): body is UploadReply {
  if (!body || typeof body !== "object") return false;
  const row = body as UploadReply;
  return (
    row.ok === true &&
    row.source_label === SOURCE_LABEL &&
    typeof row.stored === "number" &&
    typeof row.duplicate === "number"
  );
}
