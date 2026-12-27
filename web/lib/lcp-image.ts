/** Landing photo. The browser preloads this as the LCP image. */

export const LCP_IMAGE = {
  src: "/images/hero-track-curve.webp",
  srcSet:
    "/images/hero-track-curve-800.webp 800w, /images/hero-track-curve-1280.webp 1280w, /images/hero-track-curve.webp 1920w",
  sizes: "100vw",
  type: "image/webp",
  width: 1920,
  height: 1080,
  jpgSrc: "/images/hero-track-curve.jpg",
  jpgSrcSet: "/images/hero-track-curve.jpg 1920w",
} as const;
