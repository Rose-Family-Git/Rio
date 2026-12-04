"use client";

import type { PointerEvent } from "react";

/**
 * Names the pressed element as the shared hero for the next navigation.
 * About and Creators are not named, so they do not carry the hero.
 */
export function shareHero(event: PointerEvent<HTMLElement>) {
  document.querySelectorAll<HTMLElement>("[data-rio-share], .rio-hero").forEach((node) => {
    node.style.viewTransitionName = "none";
    delete node.dataset.rioShare;
  });
  const pressed = event.currentTarget;
  pressed.dataset.rioShare = "true";
  pressed.style.viewTransitionName = "rio-hero";
}
