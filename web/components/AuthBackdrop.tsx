"use client";

import { preload } from "react-dom";
import { AUTH_PHOTO } from "@/lib/auth-photo";

/** Floodlight photo in the first HTML, ahead of the form. Not the track photo. */
export function AuthBackdrop() {
  preload(AUTH_PHOTO.src, {
    as: "image",
    fetchPriority: "high",
    imageSrcSet: AUTH_PHOTO.srcSet,
    imageSizes: AUTH_PHOTO.sizes,
    type: AUTH_PHOTO.type,
  });
  return (
    <>
      <picture className="rio-auth-picture">
        <source srcSet={AUTH_PHOTO.srcSet} sizes={AUTH_PHOTO.sizes} type={AUTH_PHOTO.type} />
        <source srcSet={AUTH_PHOTO.jpgSrcSet} sizes={AUTH_PHOTO.sizes} />
        <img
          className="rio-auth-photo"
          src={AUTH_PHOTO.src}
          width={AUTH_PHOTO.width}
          height={AUTH_PHOTO.height}
          alt=""
          fetchPriority="high"
        />
      </picture>
      <div className="rio-auth-shade" aria-hidden="true" />
    </>
  );
}
