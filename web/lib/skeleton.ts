"use client";

import { useEffect } from "react";

/** No grey skeleton or loading wait may stay longer than this. */
export const SKELETON_MAX_MS = 8_000;

/**
 * When `active` stays true for `SKELETON_MAX_MS`, call `onExpire` once.
 * Clearing `active` (ready or error) cancels the timer.
 */
export function useLoadDeadline(active: boolean, onExpire: () => void): void {
  useEffect(() => {
    if (!active) return;
    const timer = window.setTimeout(onExpire, SKELETON_MAX_MS);
    return () => window.clearTimeout(timer);
  }, [active, onExpire]);
}
