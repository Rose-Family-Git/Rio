"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect, useLayoutEffect, useRef, type ReactNode } from "react";
import { startTransition } from "react";
import { flushSync } from "react-dom";
import {
  PAGE_MOTION_CEILING_MS,
  pageMovesWithViewTransitions,
  readPageMotionSupport,
  shouldPlayPageEnter,
} from "@/lib/motion";

let paintedPath: string | null = null;

function skipAuthTransition(from: string, next: string): boolean {
  const dest = next.split("?")[0] || next;
  const marketing = from === "/" || from === "/about";
  const auth = dest === "/sign-in" || dest === "/create-account" || from === "/sign-in" || from === "/create-account";
  return marketing && (dest === "/sign-in" || dest === "/create-account") || auth && (dest === "/" || dest === "/about");
}

function sameDocumentLink(anchor: HTMLAnchorElement): string | null {
  if (anchor.target && anchor.target !== "_self") return null;
  if (anchor.hasAttribute("download")) return null;
  const href = anchor.getAttribute("href");
  if (!href || href.startsWith("#")) return null;
  let url: URL;
  try {
    url = new URL(href, window.location.href);
  } catch {
    return null;
  }
  if (url.origin !== window.location.origin) return null;
  if (url.pathname === window.location.pathname && url.search === window.location.search) return null;
  return `${url.pathname}${url.search}${url.hash}`;
}

/**
 * Page enter on a client navigation. The View Transitions API runs for a
 * link click. Other navigations, and browsers without the API, use the same
 * opacity and translate animation. Form updates stay outside that API so a
 * save can clear its fields before the next keystroke.
 */
export function PageMotion({ children }: { children: ReactNode }) {
  const path = usePathname();
  const router = useRouter();
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onClick = (event: MouseEvent) => {
      if (event.defaultPrevented || event.button !== 0) return;
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      const target = event.target;
      if (!(target instanceof Element)) return;
      const anchor = target.closest("a");
      if (!(anchor instanceof HTMLAnchorElement)) return;
      const next = sameDocumentLink(anchor);
      if (!next) return;
      if (skipAuthTransition(window.location.pathname, next)) {
        // Cache Components can keep the homepage mounted across a client
        // navigation, which leaves the public top bar on Log in. A full load
        // matches a hard reload of the auth screen.
        event.preventDefault();
        window.location.assign(next);
        return;
      }
      if (!pageMovesWithViewTransitions(readPageMotionSupport())) return;
      event.preventDefault();
      event.stopPropagation();
      document.documentElement.dataset.rioVtNav = "1";
      const go = () => {
        flushSync(() => {
          startTransition(() => {
            router.push(next);
          });
        });
      };
      document.startViewTransition(go);
    };
    document.addEventListener("click", onClick, true);
    return () => document.removeEventListener("click", onClick, true);
  }, [router]);

  useLayoutEffect(() => {
    const node = ref.current;
    const previous = paintedPath;
    paintedPath = path;
    if (!node || !shouldPlayPageEnter(previous, path)) return;
    const apiNav = document.documentElement.dataset.rioVtNav === "1";
    delete document.documentElement.dataset.rioVtNav;
    if (readPageMotionSupport().reduce) return;
    document.documentElement.dataset.rioVt = "1";
    if (apiNav) return;
    node.classList.add("is-fallback");
    window.setTimeout(() => node.classList.remove("is-fallback"), PAGE_MOTION_CEILING_MS);
  }, [path]);

  return (
    <div ref={ref} className="rio-page-motion">
      {children}
    </div>
  );
}
