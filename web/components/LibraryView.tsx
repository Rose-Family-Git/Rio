"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState, type CSSProperties } from "react";
import { Footer } from "./Footer";
import { LibraryFocusCard } from "./LibraryFocusCard";
import { Nav } from "./Nav";
import { SkeletonBlocks } from "./PageSkeleton";
import { RequireUser } from "./RequireUser";
import { ApiError, api, isSignedOut, termsRequired } from "@/lib/api";
import { useLoadDeadline } from "@/lib/skeleton";
import { useAuth } from "@/lib/auth";
import { feedbackSurface } from "@/lib/feedback";
import { LIBRARY_PAGE, capacityClass, countLabel, libraryGroups, libraryPage } from "@/lib/library";
import { STAGGER_HOLD_MS, staggerPlays } from "@/lib/motion";
import type { LibraryFocus, LibraryResponse } from "@/lib/types";
import { ErrorText } from "./ErrorText";
import "./vis-13.css";
import "./ux-02a.css";

const MOBILITY = [
  { href: "/stretch", label: "Stretch" },
  { href: "/recovery", label: "Recovery" },
  { href: "/core", label: "Core" },
  { href: "/foam", label: "Foam" },
] as const;

const FAMILY_HELP = "The quality that workout builds, such as speed or endurance.";
const PHASE_HELP = "A phase is a training block. The season moves through eight of them.";
const PHASES = [1, 2, 3, 4, 5, 6, 7, 8];

type Mode = "loading" | "ready" | "error";

export function LibraryView() {
  return (
    <RequireUser title="Library" pageClass="page-library">
      <LibraryBody />
    </RequireUser>
  );
}

function LibraryBody() {
  const { athlete, status } = useAuth();
  const statusRef = useRef(status);
  useEffect(() => {
    statusRef.current = status;
  }, [status]);
  const [mode, setMode] = useState<Mode>("loading");
  const [data, setData] = useState<LibraryResponse | null>(null);
  const [problem, setProblem] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [query, setQuery] = useState("");
  const [debounced, setDebounced] = useState("");
  const [family, setFamily] = useState("All");
  const [phase, setPhase] = useState("All");
  const [arm, setArm] = useState(false);
  const [rise, setRise] = useState(false);
  const [focusIndex, setFocusIndex] = useState<number | null>(null);
  const [focusCard, setFocusCard] = useState<LibraryFocus | null>(null);
  const [focusProblem, setFocusProblem] = useState("");
  const [shownKey, setShownKey] = useState("");
  const [groupShown, setGroupShown] = useState<Record<string, number>>({});
  const pushedRef = useRef(false);

  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(query), 200);
    return () => window.clearTimeout(timer);
  }, [query]);

  useEffect(() => {
    const key = "rio-motion-page";
    const first = window.sessionStorage.getItem(key) !== "library";
    window.sessionStorage.setItem(key, "library");
    if (first) {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setArm(true);
    }
  }, []);

  useEffect(() => {
    if (!arm || mode !== "ready") return;
    // The rows rise once, after the menu is on screen. A filter does not replay it.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setRise(true);
    const timer = window.setTimeout(() => setRise(false), STAGGER_HOLD_MS);
    return () => window.clearTimeout(timer);
  }, [arm, mode]);

  useEffect(() => {
    let live = true;
    const chosenFamily = family === "All" ? "" : family;
    const chosenPhase = phase === "All" ? undefined : Number(phase);
    api
      .library({ q: debounced, family: chosenFamily, phase: chosenPhase })
      .then((body) => {
        if (!live) return;
        setData(body);
        setProblem("");
        setMode("ready");
      })
      .catch((caught) => {
        if (!live) return;
        if (isSignedOut(caught) && statusRef.current !== "in") return;
        if (termsRequired(caught)) return;
        setData(null);
        setProblem(caught instanceof ApiError ? caught.message : "The workout library could not be loaded. Try again.");
        setMode("error");
      });
    return () => {
      live = false;
    };
  }, [debounced, family, phase, attempt]);

  const expire = useCallback(() => {
    setProblem("The workout library could not be loaded. Try again.");
    setMode("error");
  }, []);
  useLoadDeadline(mode === "loading", expire);

  const filterKey = `${debounced}\0${family}\0${phase}`;
  if (shownKey !== filterKey) {
    setShownKey(filterKey);
    setGroupShown({});
  }

  const workouts = data?.workouts ?? [];
  const focusId = focusIndex === null ? null : workouts[focusIndex]?.id ?? null;

  const clearFocus = useCallback(() => {
    setFocusIndex(null);
    setFocusCard(null);
    setFocusProblem("");
  }, []);

  useEffect(() => {
    if (!focusId) return;
    let live = true;
    api
      .libraryFocus(focusId)
      .then((body) => {
        if (!live) return;
        setFocusCard(body);
        setFocusProblem("");
      })
      .catch((caught) => {
        if (!live) return;
        if (isSignedOut(caught) && statusRef.current !== "in") return;
        setFocusCard(null);
        setFocusProblem(caught instanceof ApiError ? caught.message : "That workout could not be opened.");
      });
    return () => {
      live = false;
    };
  }, [focusId]);

  const closeFocus = useCallback(() => {
    clearFocus();
    if (pushedRef.current) {
      pushedRef.current = false;
      window.history.back();
    }
  }, [clearFocus]);

  const openFocus = useCallback((index: number) => {
    setFocusCard(null);
    setFocusProblem("");
    setFocusIndex(index);
    if (!pushedRef.current) {
      window.history.pushState({ rioLibraryFocus: true }, "");
      pushedRef.current = true;
    }
  }, []);

  useEffect(() => {
    const onPop = () => {
      pushedRef.current = false;
      clearFocus();
    };
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, [clearFocus]);

  const showIds = athlete?.prefs.show_ids === true;
  const compact = athlete?.prefs.compact === true;
  const families = data?.families ?? [];
  const stickRef = useRef<HTMLFormElement>(null);
  useEffect(() => {
    const bar = stickRef.current;
    const sentinel = bar?.previousElementSibling;
    if (!bar || !sentinel) return;
    const observer = new IntersectionObserver(([entry]) => {
      bar.classList.toggle("is-stuck", !entry.isIntersecting);
    });
    observer.observe(sentinel);
    return () => observer.disconnect();
  }, [mode]);

  return (
    <div className={compact ? "page-library rio-v3 rio-vis13 is-compact" : "page-library rio-v3 rio-vis13"}>
      <Nav active="Library" pending={status !== "in"} />
      <main className={rise ? "rio-stagger" : undefined}>
        <header className="rio-hero">
          <h1>Library</h1>
          <p className="rio-range">Every workout RIO can put in your plan.</p>
        </header>
        {mode === "loading" ? <SkeletonBlocks /> : null}
        {mode !== "loading" ? (
          <>
          <div className="rio-stick-sentinel" aria-hidden="true" />
          <form className="rio-library" ref={stickRef} onSubmit={(event) => event.preventDefault()}>
            <label className="rio-library-search" htmlFor="library-search">
              Search
              <input
                id="library-search"
                value={query}
                placeholder="Search workouts"
                onChange={(event) => setQuery(event.target.value)}
              />
            </label>
            <div className="rio-library-filters">
              <label htmlFor="library-capacity">
                <span className="rio-filter-label">
                  What it trains
                  <HelpTip text={FAMILY_HELP} label="What it trains: help" />
                </span>
                <select id="library-capacity" value={family} onChange={(event) => setFamily(event.target.value)}>
                  <option value="All">All</option>
                  {families.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.label}
                    </option>
                  ))}
                </select>
              </label>
              <label htmlFor="library-phase">
                <span className="rio-filter-label">
                  Phase
                  <HelpTip text={PHASE_HELP} label="Phase: help" />
                </span>
                <select id="library-phase" value={phase} onChange={(event) => setPhase(event.target.value)}>
                  <option value="All">All</option>
                  {PHASES.map((item) => (
                    <option key={item} value={String(item)}>
                      Phase {item}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            {mode === "ready" && data ? (
              <p className="rio-week-meta rio-lib-count" role="status">{countLabel(data.count)}</p>
            ) : null}
          </form>
          </>
        ) : null}
        {mode === "error" ? (
          <div className="rio-load-error">
            <ErrorText>{problem}</ErrorText>
            <button type="button" className="rio-primary" onClick={() => setAttempt((value) => value + 1)}>
              Try again
            </button>
          </div>
        ) : null}
        {mode === "ready" && data ? (
          <>
            <section className="rio-lib-mobility" aria-labelledby="rio-lib-mobility-title">
              <h2 id="rio-lib-mobility-title">Mobility & recovery</h2>
              <ul>
                {MOBILITY.map((item) => (
                  <li key={item.href}>
                    <Link href={item.href}>{item.label}</Link>
                  </li>
                ))}
              </ul>
            </section>
            {data.count === 0 ? (
              <p className="rio-empty">No workouts.</p>
            ) : (
              <>
                <LibraryGroups
                  workouts={workouts}
                  showIds={showIds}
                  groupShown={groupShown}
                  onShowMore={(id) =>
                    setGroupShown((current) => ({ ...current, [id]: (current[id] ?? LIBRARY_PAGE) + LIBRARY_PAGE }))
                  }
                  onOpen={openFocus}
                />
              </>
            )}
          </>
        ) : null}
        <Footer page="library" />
      </main>
      {focusIndex !== null && focusCard && focusCard.id === focusId ? (
        <LibraryFocusCard
          card={focusCard}
          index={focusIndex}
          total={workouts.length}
          onClose={closeFocus}
          onPrev={() => {
            setFocusCard(null);
            setFocusIndex((value) => (value === null ? value : Math.max(0, value - 1)));
          }}
          onNext={() => {
            setFocusCard(null);
            setFocusIndex((value) => (value === null ? value : Math.min(workouts.length - 1, value + 1)));
          }}
        />
      ) : null}
      {focusIndex !== null && focusProblem ? (
        <div className="rio-lib-focus" role="presentation">
          <button type="button" className="rio-lib-focus-backdrop" aria-label="Dismiss overlay" onClick={closeFocus} />
          <div className="rio-lib-focus-panel" role="dialog" aria-modal="true" data-surface={feedbackSurface("choice")} aria-label="Workout">
            <span className="rio-lib-focus-handle" aria-hidden="true" />
            <p className="rio-error">{focusProblem}</p>
            <button type="button" className="rio-lib-focus-close" onClick={closeFocus} aria-label="Close">×</button>
          </div>
        </div>
      ) : null}
    </div>
  );
}

function LibraryGroups({
  workouts,
  showIds,
  groupShown,
  onShowMore,
  onOpen,
}: {
  workouts: LibraryResponse["workouts"];
  showIds: boolean;
  groupShown: Record<string, number>;
  onShowMore: (id: string) => void;
  onOpen: (index: number) => void;
}) {
  const indexed = workouts.map((row, index) => ({ row, index }));
  const groups = libraryGroups(indexed, (item) => item.row.capacity || "");
  const startOpen = groups.length === 1;
  const [openIds, setOpenIds] = useState<Set<string>>(() => new Set(startOpen ? groups.map((group) => group.id) : []));
  const groupKey = groups.map((group) => group.id).join("|");
  const [seenKey, setSeenKey] = useState(groupKey);
  if (seenKey !== groupKey) {
    setSeenKey(groupKey);
    setOpenIds(new Set(groups.length === 1 ? groups.map((group) => group.id) : []));
  }
  function setGroup(id: string, isOpen: boolean) {
    setOpenIds((current) => {
      const next = new Set(current);
      if (isOpen) next.add(id);
      else next.delete(id);
      return next;
    });
  }
  return (
    <>
      <nav className="rio-lib-jumps" aria-label="Workout groups">
        {groups.map((group) => (
          <a
            key={group.id}
            href={`#${group.id}`}
            onClick={() => setGroup(group.id, true)}
          >
            {group.name}
          </a>
        ))}
      </nav>
      <div className="rio-lib">
        {groups.map((group) => {
          const limit = groupShown[group.id] ?? LIBRARY_PAGE;
          const visible = libraryPage(group.rows, limit);
          return (
          <details
            key={group.id}
            id={group.id}
            className="rio-lib-fold"
            open={openIds.has(group.id)}
            onToggle={(event) => setGroup(group.id, event.currentTarget.open)}
          >
            <summary className="rio-lib-group">{group.name}</summary>
            <div className="rio-lib-fold-rows">
              {visible.map(({ row, index }) => (
                <button
                  key={row.id}
                  type="button"
                  className={staggerPlays(index) ? "rio-lib-row is-in-stagger" : "rio-lib-row"}
                  style={staggerPlays(index) ? ({ "--stagger-i": String(index) } as CSSProperties) : undefined}
                  onClick={() => onOpen(index)}
                >
                  <div className="rio-lib-main">
                    <div className="rio-lib-name">{row.description || "—"}</div>
                    {showIds ? <div className="rio-lib-id">{row.id}</div> : null}
                  </div>
                  <div className={capacityClass(row.family)}>{row.capacity || "—"}</div>
                </button>
              ))}
            </div>
            {limit < group.rows.length ? (
              <button type="button" className="rio-secondary rio-lib-more" onClick={() => onShowMore(group.id)}>
                Show more
              </button>
            ) : null}
          </details>
          );
        })}
      </div>
    </>
  );
}

function HelpTip({ text, label }: { text: string; label: string }) {
  const [open, setOpen] = useState(false);
  const tipId = `help-${label.replace(/\s+/g, "-").toLowerCase()}`;
  return (
    <span className={open ? "rio-help is-open" : "rio-help"}>
      <button
        type="button"
        className="rio-help-btn"
        aria-label={label}
        aria-expanded={open}
        aria-describedby={open ? tipId : undefined}
        onClick={() => setOpen((value) => !value)}
        onKeyDown={(event) => {
          if (event.key === "Escape") setOpen(false);
        }}
      >
        ?
      </button>
      <span className="rio-help-tip" id={tipId} role="tooltip">
        {text}
      </span>
    </span>
  );
}
