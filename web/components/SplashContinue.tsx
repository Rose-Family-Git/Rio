"use client";

import { createContext, useContext } from "react";

export const SplashContinueContext = createContext<() => void>(() => {});

export function SplashContinue() {
  const onContinue = useContext(SplashContinueContext);
  return (
    <button type="button" className="rio-primary rio-splash-go" onClick={onContinue}>
      Get started
    </button>
  );
}
