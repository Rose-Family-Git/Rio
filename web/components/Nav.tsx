"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { PublicReviewsLink } from "./PublicReviewsLink";
import { WakeHint } from "./LoadingScreen";
import "./web-01.css";
import { api, stopPreview } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { teamsEnabled } from "@/lib/flags";
import { useReviewsEnabled } from "@/lib/reviews-flag";
import { forgetLanding, landingPath, rememberedLanding, rememberLanding } from "@/lib/landing";
import { PHONE_HEADER_QUERY, stepHeaderScroll } from "@/lib/header-scroll";
import { navShouldArm } from "@/lib/motion";
import { navPath, parentTab, sameNavPath } from "@/lib/nav-tab";
import { STANDING_REVIEW_HREF } from "@/lib/review-prompt";
import { nextSessionDate, sessionHref } from "@/lib/session";

const NAV = [
  { href: "/home", label: "Home" },
  { href: "/plan", label: "Plan" },
  { href: "/library", label: "Library" },
  { href: "/activity", label: "Activity" },
  { href: "/more", label: "More" },
];

const PHONE_NAV = [
  { href: "/home", label: "Home" },
  { href: "/plan", label: "Plan" },
  { href: "/activity", label: "Activity" },
  { href: "/library", label: "Library" },
  { href: "/more", label: "More" },
];

const TRAINING = [
  { href: "/library", label: "Library" },
  { href: "/stretch", label: "Stretching" },
  { href: "/recovery", label: "Recovery" },
  { href: "/core", label: "Core" },
  { href: "/foam", label: "Foam rolling" },
];

const MORE = [
  { href: "/past-seasons", label: "Past seasons" },
  { href: "/when-to-start", label: "When to start" },
  { href: "/profile", label: "Profile" },
  { href: "/settings", label: "Settings" },
  { href: "/coach-signup", label: "Coach sign-up" },
  { href: STANDING_REVIEW_HREF, label: "Review Rio" },
  { href: "/guide", label: "Guide" },
  { href: "/about", label: "About" },
  { href: "/creators", label: "Creators" },
];

export function Nav({
  active,
  pending = false,
  signedIn = false,
}: {
  active?: string;
  pending?: boolean;
  /** About sets this when the request already carries the session cookie. */
  signedIn?: boolean;
}) {
  const path = usePathname();
  const router = useRouter();
  const { status, athlete, signOut } = useAuth();
  const reviewsOn = useReviewsEnabled();
  const coach = teamsEnabled() && athlete?.role === "coach";
  const listedMore = (reviewsOn ? MORE : MORE.filter((item) => !item.href.startsWith("/review"))).filter(
    (item) => item.href !== "/coach-signup" || (teamsEnabled() && athlete?.role !== "coach"),
  );
  const moreLinks = coach ? [{ href: "/team", label: "Team" }, ...listedMore] : listedMore;
  const [arm, setArm] = useState(false);
  const [away, setAway] = useState(false);
  const [phone, setPhone] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const menuButtonRef = useRef<HTMLButtonElement>(null);
  const [brand, setBrand] = useState("/");
  const [planned, setPlanned] = useState<string | null>(null);
  const showApp = status === "in" || (pending && status === "loading") || (signedIn && status !== "out");
  const here = navPath(path);
  const parent = parentTab(here);
  const trainingOpen =
    parent === "Library" ||
    here === "/training" ||
    active === "Library" ||
    active === "Stretching" ||
    active === "Recovery" ||
    active === "Core" ||
    active === "Foam rolling";
  const teamPath = here === "/team" || here.startsWith("/team/");
  const moreOpen =
    (parent === "More" && !teamPath) ||
    MORE.some((item) => sameNavPath(here, item.href)) ||
    here === "/coach-signup" ||
    active === "More" ||
    (phone && coach && (teamPath || active === "Team"));
  const admin = athlete?.role === "admin";
  const pages = phone
    ? PHONE_NAV
    : coach
      ? [{ href: "/home", label: "Home" }, { href: "/team", label: "Team" }, ...NAV.slice(1)]
      : NAV;
  const startSession = sessionHref(athlete?.next_session || planned);

  useEffect(() => {
    const key = "rio-nav-path";
    const previous = window.sessionStorage.getItem(key);
    // The underline grows once per page. A control on the same page does not replay it.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setArm(navShouldArm(previous, path));
    window.sessionStorage.setItem(key, path);
    setMenuOpen(false);
    const active = document.querySelector<HTMLElement>(".rio-subnav a.is-active");
    active?.scrollIntoView({ inline: "nearest", block: "nearest" });
  }, [path]);

  useEffect(() => {
    const query = window.matchMedia(PHONE_HEADER_QUERY);
    const sync = () => setPhone(query.matches);
    sync();
    query.addEventListener("change", sync);
    return () => query.removeEventListener("change", sync);
  }, []);

  useEffect(() => {
    const query = window.matchMedia(PHONE_HEADER_QUERY);
    let frame = 0;
    let state = stepHeaderScroll({ hidden: false, anchorY: 0 }, window.scrollY, query.matches);
    // The bar follows the page scroll. A route change reads the new scroll position.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setAway(state.hidden);

    const read = () => {
      const next = stepHeaderScroll(state, window.scrollY, query.matches);
      if (next.hidden !== state.hidden) setAway(next.hidden);
      state = next;
    };
    const onScroll = () => {
      if (frame) return;
      frame = window.requestAnimationFrame(() => {
        frame = 0;
        read();
      });
    };
    const onMode = () => {
      state = { hidden: false, anchorY: window.scrollY };
      if (!query.matches) setAway(false);
      else read();
    };

    window.addEventListener("scroll", onScroll, { passive: true });
    query.addEventListener("change", onMode);
    return () => {
      window.removeEventListener("scroll", onScroll);
      query.removeEventListener("change", onMode);
      if (frame) window.cancelAnimationFrame(frame);
    };
  }, [path]);

  useEffect(() => {
    const place = () => {
      document.querySelectorAll<HTMLElement>(".rio-links, .rio-subnav").forEach((row) => {
        const bar = row.querySelector<HTMLElement>(":scope > .rio-nav-indicator");
        const current = row.querySelector<HTMLElement>(":scope > a.is-active");
        if (!bar) return;
        // The active tab is already marked in CSS. This bar takes over after it has a width,
        // and the first placement does not slide in from zero.
        bar.style.transition = "none";
        if (!current) {
          bar.style.width = "0px";
          bar.classList.remove("is-set");
          return;
        }
        const parent = row.getBoundingClientRect();
        const box = current.getBoundingClientRect();
        bar.style.width = `${box.width}px`;
        bar.style.transform = `translate3d(${box.left - parent.left}px, 0, 0)`;
        bar.classList.add("is-set");
        window.requestAnimationFrame(() => {
          bar.style.transition = "";
        });
      });
    };
    place();
    window.addEventListener("resize", place);
    return () => window.removeEventListener("resize", place);
  }, [path, trainingOpen, moreOpen, menuOpen, showApp, coach, reviewsOn]);

  useEffect(() => {
    if (!menuOpen) return;
    const close = (event: MouseEvent) => {
      if (!menuRef.current?.contains(event.target as Node)) setMenuOpen(false);
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setMenuOpen(false);
      menuButtonRef.current?.focus();
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", onKey);
    };
  }, [menuOpen]);

  useEffect(() => {
    if (status !== "in") return;
    const cached = rememberedLanding();
    if (cached) {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setBrand(cached);
    }
    let live = true;
    void api
      .currentSeason()
      .then((season) => {
        if (!live) return;
        const next = landingPath(season);
        rememberLanding(next);
        setBrand(next);
        setPlanned(nextSessionDate(season));
      })
      .catch(() => {
        if (!live) return;
        // Transient errors, aborts, and 5xx keep the cached landing. Default is /home.
        setBrand(rememberedLanding() ?? "/home");
      });
    return () => {
      live = false;
    };
  }, [status]);

  const headerClass = ["rio-nav", showApp ? "" : "rio-nav-signed-out", showApp && arm ? "rio-nav-arm" : "", away ? "is-away" : ""]
    .filter(Boolean)
    .join(" ");

  const onSignOut = () => {
    stopPreview();
    forgetLanding();
    void signOut().then(() => {
      router.replace("/sign-in");
      router.refresh();
    });
  };

  if (!showApp) {
    return (
      <header className={headerClass}>
        <div className="rio-nav-top" inert={away ? true : undefined}>
          <div className="rio-nav-row">
            <Link className="rio-brand" href="/">
              RIO
            </Link>
            {status === "loading" || pending ? null : (
              <div className="rio-web01-nav-actions">
                <PublicReviewsLink />
                <Link className="rio-signed-out-login" href="/sign-in">
                  Log in
                </Link>
              </div>
            )}
          </div>
        </div>
      </header>
    );
  }

  const subnav = trainingOpen ? (
    <nav className="rio-subnav" aria-label="Library">
      <span className="rio-nav-indicator" aria-hidden="true" />
      {TRAINING.map((item) => {
        const on = sameNavPath(here, item.href) || active === item.label;
        return (
          <Link key={item.href} href={item.href} className={on ? "is-active" : undefined} aria-current={on ? "page" : undefined}>
            {item.label}
          </Link>
        );
      })}
    </nav>
  ) : moreOpen ? (
    <nav className="rio-subnav" aria-label="More">
      <span className="rio-nav-indicator" aria-hidden="true" />
      {moreLinks.map((item) => {
        const on = sameNavPath(here, item.href) || (item.href === "/team" && teamPath);
        return (
          <Link key={item.href} href={item.href} className={on ? "is-active" : undefined} aria-current={on ? "page" : undefined}>
            {item.label}
          </Link>
        );
      })}
    </nav>
  ) : null;

  return (
    <>
      <header className={headerClass}>
        <div className="rio-nav-top" inert={away ? true : undefined}>
          <WakeHint />
          <div className="rio-nav-row">
            <Link
              className="rio-brand"
              href={status === "in" ? brand : "/"}
              onClick={(event) => {
                if (status !== "in") return;
                const target = rememberedLanding() || (brand === "/home" || brand === "/start" ? brand : null);
                if (!target) return;
                event.preventDefault();
                router.push(target);
              }}
            >
              RIO
            </Link>
          </div>
        </div>
        <nav className="rio-links" aria-label="Pages">
          <span className="rio-nav-indicator" aria-hidden="true" />
          {pages.map((item) => {
            const on =
              item.label === "Library"
                ? trainingOpen
                : item.label === "More"
                  ? moreOpen && !trainingOpen
                  : trainingOpen || moreOpen
                    ? false
                    : active
                      ? item.label === active
                      : parent
                        ? item.label === parent
                        : here === item.href;
            return (
              <Link key={item.href} href={item.href} className={on ? "is-active" : undefined} aria-current={on ? "page" : undefined}>
                {item.label}
              </Link>
            );
          })}
          {admin ? (
            <Link href="/admin" className={here === "/admin" || here.startsWith("/admin/") ? "is-active" : undefined}>
              Admin
            </Link>
          ) : null}
          <Link className="rio-start-session rio-desktop-cta" href={startSession}>
            Start session
          </Link>
          <button type="button" className="rio-logout rio-desktop-logout" onClick={onSignOut}>
            Log out
          </button>
          <div className={menuOpen ? "rio-overflow is-open" : "rio-overflow"} ref={menuRef}>
            <button
              type="button"
              className="rio-overflow-toggle"
              ref={menuButtonRef}
              aria-expanded={menuOpen}
              aria-haspopup="menu"
              aria-controls="rio-account-menu"
              onClick={() => setMenuOpen((open) => !open)}
            >
              <span className="rio-menu-phone">Menu</span>
              <span className="rio-menu-desk">Account</span>
            </button>
            <div className="rio-overflow-panel" id="rio-account-menu">
              <Link className={path === "/settings" ? "rio-account-link is-active" : "rio-account-link"} href="/settings">
                Settings
              </Link>
              <Link className={path === "/profile" ? "rio-account-link is-active" : "rio-account-link"} href="/profile">
                Profile
              </Link>
              <Link className={path === "/guide" ? "rio-account-link is-active" : "rio-account-link"} href="/guide">
                Guide
              </Link>
              {admin && phone ? (
                <Link
                  className={here === "/admin" || here.startsWith("/admin/") ? "rio-account-link is-active" : "rio-account-link"}
                  href="/admin"
                >
                  Admin
                </Link>
              ) : null}
              {coach ? (
                <Link className={teamPath ? "rio-account-link is-active" : "rio-account-link"} href="/team">
                  Team
                </Link>
              ) : null}
              <Link className="rio-start-session" href={startSession}>
                Start session
              </Link>
              <button type="button" className="rio-logout" onClick={onSignOut}>
                Log out
              </button>
            </div>
          </div>
        </nav>
        {phone ? null : subnav}
      </header>
      {phone ? subnav : null}
    </>
  );
}
