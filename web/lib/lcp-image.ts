/** Landing photo. The browser preloads this as the LCP image. */

export const LCP_IMAGE = {
  src: "/photos/startup-track-1200.webp",
  srcSet: "/photos/startup-track-800.webp 800w, /photos/startup-track-1200.webp 1200w",
  sizes: "100vw",
  type: "image/webp",
  width: 1200,
  height: 675,
  jpgSrcSet: "/photos/startup-track-800.jpg 800w, /photos/startup-track.jpg 1600w",
} as const;
