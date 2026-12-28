"use client";

export function ScrollCue() {
  return (
    <a
      className="rio-hero-scroll"
      href="#start-the-season"
      aria-label="Scroll down to start the season"
      onClick={(event) => {
        const target = document.getElementById("start-the-season");
        if (!target) return;
        event.preventDefault();
        const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        target.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" });
        if (history.replaceState) history.replaceState(null, "", "#start-the-season");
      }}
    >
      <span className="rio-hero-scroll-rule" aria-hidden="true" />
      <span className="rio-hero-scroll-copy">
        SCROLL DOWN
        <br />
        TO START THE SEASON
      </span>
    </a>
  );
}
