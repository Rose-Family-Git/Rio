"use client";

import { useEffect, useRef, type ReactNode } from "react";

/** Scroll scrim, section reveals, and reduced-motion stillness for the signed-out homepage. */
export function HomepageMotion({ children }: { children: ReactNode }) {
  const root = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const node = root.current;
    if (!node) return;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduce) {
      node.classList.add("is-still");
      node.style.setProperty("--rio-home-scroll", "0");
      return;
    }
    node.classList.add("is-armed");

    const onScroll = () => {
      const hero = node.querySelector(".rio-hero");
      const height = hero instanceof HTMLElement ? hero.offsetHeight : window.innerHeight;
      const progress = Math.min(1, Math.max(0, window.scrollY / Math.max(1, height)));
      node.style.setProperty("--rio-home-scroll", progress.toFixed(3));
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });

    const seen = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) entry.target.classList.add("is-in");
        }
      },
      { threshold: 0.18 },
    );
    node.querySelectorAll("[data-reveal]").forEach((el) => seen.observe(el));

    return () => {
      window.removeEventListener("scroll", onScroll);
      seen.disconnect();
    };
  }, []);

  return (
    <div ref={root} className="rio-home-motion">
      {children}
    </div>
  );
}
