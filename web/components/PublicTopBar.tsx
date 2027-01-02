"use client";

import Link from "next/link";
import { useEffect, useId, useRef, useState } from "react";
import "./public-top-bar.css";

const LINKS = [
  { href: "/#start-the-season", label: "How it works" },
  { href: "/for-coaches", label: "For Coaches" },
  { href: "/about", label: "About" },
] as const;

export function PublicTopBar({
  variant = "public",
  loginHref = "/sign-in",
  pending = false,
}: {
  variant?: "hero" | "public";
  loginHref?: string;
  pending?: boolean;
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

  return (
    <header
      ref={root}
      className={`rio-public-top rio-public-top-${variant}`}
      data-public-bar={variant}
    >
      <nav className="rio-public-top-links" aria-label="Signed out">
        {pending
          ? null
          : LINKS.map((link) => (
              <Link key={link.href} href={link.href}>
                {link.label}
              </Link>
            ))}
      </nav>
      {variant === "public" ? (
        <Link className="rio-brand rio-public-top-brand" href="/" aria-label="RIO">
          RIO
        </Link>
      ) : (
        <span className="rio-public-top-brand-slot" aria-hidden="true" />
      )}
      <div className="rio-public-top-end">
        {pending ? null : (
          <>
            <Link className="rio-public-top-login" href={loginHref}>
              Log in
            </Link>
            {variant === "public" ? (
              <Link className="rio-public-top-get" href="/create-account">
                Get started
              </Link>
            ) : null}
            <button
              type="button"
              className="rio-public-top-menu"
              aria-label="Menu"
              aria-expanded={open}
              aria-controls={menuId}
              onClick={() => setOpen((value) => !value)}
            >
              Menu
            </button>
          </>
        )}
      </div>
      <div id={menuId} className="rio-public-top-panel" hidden={!open || pending}>
        {LINKS.map((link) => (
          <Link key={link.href} href={link.href} onClick={close}>
            {link.label}
          </Link>
        ))}
        {variant === "hero" ? (
          <Link href="/" onClick={close}>
            RIO
          </Link>
        ) : null}
        <Link href={loginHref} onClick={close}>
          Log in
        </Link>
        {variant === "public" ? (
          <Link href="/create-account" onClick={close}>
            Get started
          </Link>
        ) : null}
      </div>
    </header>
  );
}
