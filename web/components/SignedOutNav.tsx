"use client";

import Link from "next/link";
import { useEffect, useId, useRef, useState } from "react";
import { PublicReviewsLink } from "./PublicReviewsLink";
import "./signed-out-nav.css";

export function SignedOutNav({
  tone = "paper",
  loginHref = "/sign-in",
  showReviews = false,
}: {
  tone?: "photo" | "paper";
  loginHref?: string;
  showReviews?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const menuId = useId();
  const root = useRef<HTMLElement>(null);

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    const onPointer = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", onPointer);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("pointerdown", onPointer);
    };
  }, [open]);

  const close = () => setOpen(false);
  const toneClass = tone === "photo" ? "rio-signed-out-photo rio-splash-bar" : "rio-signed-out-paper";

  return (
    <header
      ref={root}
      className={`rio-nav rio-nav-signed-out rio-signed-out-nav ${toneClass}`}
    >
      <div className="rio-nav-row">
        <Link className="rio-brand" href="/">
          RIO
        </Link>
        <nav className="rio-signed-out-desktop" aria-label="Signed out">
          <Link href="/#start-the-season">How it works</Link>
          <Link href="/for-coaches">For Coaches</Link>
          <Link href="/about">About</Link>
          {showReviews ? <PublicReviewsLink /> : null}
          <Link className="rio-signed-out-login" href={loginHref}>
            Log in
          </Link>
          <Link className="rio-primary rio-signed-out-get" href="/create-account">
            Get started
          </Link>
        </nav>
        <div className="rio-signed-out-mobile">
          <Link className="rio-primary rio-signed-out-get" href="/create-account">
            Get started
          </Link>
          <button
            type="button"
            className="rio-signed-out-menu"
            aria-label="Menu"
            aria-expanded={open}
            aria-controls={menuId}
            onClick={() => setOpen((value) => !value)}
          >
            <span aria-hidden="true" />
            <span aria-hidden="true" />
            <span aria-hidden="true" />
          </button>
        </div>
      </div>
      <div id={menuId} className="rio-signed-out-panel" hidden={!open}>
        <Link href="/#start-the-season" onClick={close}>
          How it works
        </Link>
        <Link href="/for-coaches" onClick={close}>
          For Coaches
        </Link>
        <Link href="/about" onClick={close}>
          About
        </Link>
        {showReviews ? <PublicReviewsLink /> : null}
        <Link className="rio-signed-out-login" href={loginHref} onClick={close}>
          Log in
        </Link>
      </div>
    </header>
  );
}
