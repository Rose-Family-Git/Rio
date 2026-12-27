"use client";

import { createContext, useContext } from "react";

export const SplashContinueContext = createContext<() => void>(() => {});

export function SplashContinue() {
  const onContinue = useContext(SplashContinueContext);
  return (
    <button type="button" className="rio-primary rio-splash-go rio-hero-go" onClick={onContinue}>
      <span className="rio-hero-go-pill">Get started</span>
      <span className="rio-hero-go-arrow" aria-hidden="true">
        →
      </span>
    </button>
  );
}
