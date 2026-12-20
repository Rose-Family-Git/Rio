/** Same-origin focus clip. A poster shows until Play. The CSP media-src is 'self'. */

export const FOCUS_CLIP_SRC = "/focus/clip.mp4";

export const FOCUS_CLIP_POSTER = "/focus/poster.png";

/** The shipped file is a 1-second placeholder. A real demo clip is not commissioned. */
export const FOCUS_CLIP_READY = false;

export function focusClipIsSameOrigin(path: string): boolean {
  return path.startsWith("/") && !path.startsWith("//") && !path.includes("://");
}

export function focusClipReady(): boolean {
  return FOCUS_CLIP_READY;
}
