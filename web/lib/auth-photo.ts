/** Log-in photo. The browser preloads this the same way as the splash hero. */

export const AUTH_PHOTO = {
  src: "/photos/login.webp",
  srcSet: "/photos/login-800.webp 800w, /photos/login.webp 1600w",
  sizes: "100vw",
  type: "image/webp",
  width: 1600,
  height: 1066,
  jpgSrcSet: "/photos/login-800.jpg 800w, /photos/login.jpg 1600w",
} as const;
