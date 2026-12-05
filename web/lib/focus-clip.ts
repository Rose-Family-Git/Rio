/** Same-origin focus clip. A poster shows until Play. The CSP media-src is 'self'. */

export const FOCUS_CLIP_SRC = "/focus/clip.mp4";

export const FOCUS_CLIP_POSTER = "/focus/poster.png";

export function focusClipIsSameOrigin(path: string): boolean {
  return path.startsWith("/") && !path.startsWith("//") && !path.includes("://");
}
