"use client";

import { useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { ApiError, api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import {
  HELD_DETAIL,
  HELD_HEADING,
  LIVE_DETAIL,
  LIVE_HEADING,
  PR_HINT,
  REVIEWS_UNCONFIGURED,
  STAR_COUNT,
  hiddenFieldName,
  postingAs,
  prProblem,
  reviewPhase,
  reviewTextProblem,
  savedStars,
  starLabel,
  starsProblem,
  type ReviewPhase,
} from "@/lib/review-form";
import type { ReviewRow } from "@/lib/types";
import { filedSource, isPromptSource, promptStanding, type PromptSource } from "@/lib/review-prompt";
import { numericInputMode } from "@/lib/numeric-input";
import { formatInputValue } from "@/lib/formatted-input";
import { ErrorText, LoadError } from "./ErrorText";
import { Footer } from "./Footer";
import { Nav } from "./Nav";
import { RequireUser } from "./RequireUser";
import { ReviewPrompt } from "./ReviewPrompt";
import { UsernameFinish } from "./UsernameFinish";

/** Review Rio. One form, then "Thanks, it's live" or a held state. */
export function ReviewForm({ source = "" }: { source?: string }) {
  return (
    <RequireUser title="Review Rio" pageClass="page-review">
      <ReviewBody source={source} />
    </RequireUser>
  );
}

function ReviewBody({ source }: { source: string }) {
  const { athlete } = useAuth();
  const [mode, setMode] = useState<"loading" | "closed" | "username" | "ready" | "error">("loading");
  const [problem, setProblem] = useState("");
  const [phase, setPhase] = useState<ReviewPhase>("form");
  const [announced, setAnnounced] = useState(false);
  const [username, setUsername] = useState("");
  const [token, setToken] = useState("");
  const [hiddenName, setHiddenName] = useState("rio_hp_field");
  const [review, setReview] = useState<ReviewRow | null>(null);
  const [text, setText] = useState("");
  const [clock, setClock] = useState("");
  const [stars, setStars] = useState<number | null>(null);
  const [fieldError, setFieldError] = useState("");
  const [busy, setBusy] = useState(false);
  const [card, setCard] = useState<PromptSource | null>(null);
  const standing = promptStanding(source);
  const explicitSource = filedSource(source);

  useEffect(() => {
    let live = true;
    Promise.all([api.reviewMine(), api.username()])
      .then(([mine, name]) => {
        if (!live) return;
        const handle = String(name.username || "").trim();
        setUsername(handle);
        setToken(mine.form_token || "");
        setHiddenName(hiddenFieldName(mine.hidden_field || ""));
        setReview(mine.review);
        if (!handle) {
          setMode("username");
          return;
        }
        if (mine.review) {
          setText(mine.review.body || "");
          setClock(mine.review.pr || "");
          setStars(savedStars(mine.review.stars));
          setPhase(reviewPhase(mine.review.reason_code, true));
        }
        if (mine.form_configured === false || !(mine.form_token || "").trim()) setFieldError(REVIEWS_UNCONFIGURED);
        setMode("ready");
      })
      .catch((caught) => {
        if (!live) return;
        if (caught instanceof ApiError && (caught.status === 404 || caught.reason === "reviews_disabled")) {
          setMode("closed");
          return;
        }
        setProblem(caught instanceof ApiError ? caught.message : "This page could not be opened.");
        setMode("error");
      });
    return () => {
      live = false;
    };
  }, []);

  useEffect(() => {
    let live = true;
    void api
      .reviewPrompt(standing)
      .then((body) => {
        if (!live) return;
        setCard(body.ask && isPromptSource(body.source) ? body.source : null);
      })
      .catch(() => {
        if (live) setCard(null);
      });
    return () => {
      live = false;
    };
  }, [standing]);

  useEffect(() => {
    if (!announced) return;
    const id = phase === "live" ? "review-live-title" : "review-held-title";
    document.getElementById(id)?.focus();
  }, [announced, phase]);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const starIssue = starsProblem(stars);
    const textIssue = reviewTextProblem(text);
    const clockIssue = prProblem(clock);
    const issue = starIssue || textIssue || clockIssue;
    if (issue) {
      setFieldError(issue);
      if (starIssue) document.getElementById("review-stars")?.focus();
      return;
    }
    const data = new FormData(event.currentTarget);
    const trap = String(data.get(hiddenName) ?? "");
    setBusy(true);
    setFieldError("");
    try {
      const saved = await api.saveReview(
        {
          body: text.trim(),
          pr: clock.trim(),
          form_token: token,
          stars,
          source: explicitSource || (review == null && standing ? "standing_link" : ""),
          [hiddenName]: trap,
        },
        review != null,
      );
      const next = saved.review;
      setReview(next);
      setToken(saved.form_token || token);
      setHiddenName(hiddenFieldName(saved.hidden_field || hiddenName));
      if (next) {
        setText(next.body || "");
        setClock(next.pr || "");
        setStars(savedStars(next.stars) ?? stars);
      }
      setPhase(reviewPhase(saved.reason_code || next?.reason_code, true));
      setAnnounced(true);
    } catch (caught) {
      setFieldError(caught instanceof ApiError ? caught.message : "That review could not be saved.");
      setBusy(false);
      return;
    }
    setBusy(false);
  }

  if (mode === "loading") {
    return (
      <div className="page-review">
        <Nav active="More" />
        <main>
          <p className="rio-wait">Loading</p>
        </main>
      </div>
    );
  }
  if (mode === "closed") {
    return (
      <div className="page-missing rio-v3">
        <Nav active="More" />
        <main>
          <p className="rio-missing-mark">RIO</p>
          <h1>Page not found</h1>
          <p>That address is not a page in RIO.</p>
          <Link className="rio-primary rio-missing-home" href="/">
            Back home
          </Link>
        </main>
      </div>
    );
  }
  if (mode === "username") {
    return (
      <div className="page-review rio-v3">
        <Nav active="More" />
        <main>
          <p className="rio-note">Reviews show this username. Your account name stays private.</p>
          <UsernameFinish leaveHref="/review" />
        </main>
      </div>
    );
  }
  if (mode === "error") {
    return (
      <div className="page-review">
        <Nav active="More" />
        <main>
          <LoadError message={problem} onRetry={() => window.location.reload()} />
        </main>
      </div>
    );
  }

  const compact = athlete?.prefs.compact === true;
  const asLine = postingAs(username);

  return (
    <div className={compact ? "page-review rio-v3 is-compact" : "page-review rio-v3"}>
      <Nav active="More" />
      <main>
        {card && phase === "form" ? (
          <ReviewPrompt source={card} standing={standing} onPage onOptOut={() => setCard(null)} />
        ) : null}
        {phase === "form" ? (
          <form className="rio-review-form" onSubmit={onSubmit} noValidate>
            <h1>Review Rio</h1>
            <p className="rio-review-as">{asLine}</p>
            <p className="rio-review-lede">One review. The 800 is optional and self-reported.</p>
            {fieldError ? <ErrorText>{fieldError}</ErrorText> : null}
            <p id="review-stars-label" className="rio-review-stars-label">
              Star rating
            </p>
            <div
              id="review-stars"
              className="rio-review-stars"
              role="radiogroup"
              aria-labelledby="review-stars-label"
              aria-required="true"
              tabIndex={-1}
            >
              {Array.from({ length: STAR_COUNT }, (_, index) => {
                const count = index + 1;
                const on = stars != null && count <= stars;
                return (
                  <label key={count} className={on ? "rio-review-star is-on" : "rio-review-star"}>
                    <input
                      type="radio"
                      name="stars"
                      value={String(count)}
                      checked={stars === count}
                      onChange={() => setStars(count)}
                    />
                    <Star />
                    <span className="rio-sr">{starLabel(count)}</span>
                  </label>
                );
              })}
            </div>
            <label htmlFor="review-body">Review</label>
            <textarea
              id="review-body"
              name="body"
              maxLength={500}
              value={text}
              onChange={(event) => setText(event.target.value)}
            />
            <label htmlFor="review-pr">800, optional</label>
            <input
              id="review-pr"
              className="rio-review-pr-input"
              name="pr"
              inputMode={numericInputMode("clock")}
              autoComplete="off"
              aria-describedby="review-pr-hint"
              value={clock}
              onChange={(event) => setClock(formatInputValue(event.target.value, "race800"))}
            />
            <p id="review-pr-hint" className="rio-review-hint">
              {PR_HINT}
            </p>
            <input
              className="rio-review-trap"
              type="text"
              name={hiddenName}
              defaultValue=""
              tabIndex={-1}
              autoComplete="off"
              data-lpignore="true"
              data-1p-ignore=""
              aria-hidden="true"
            />
            <button className="rio-primary" type="submit" disabled={busy}>
              {busy ? "Posting…" : review ? "Save review" : "Post review"}
            </button>
          </form>
        ) : null}
        {phase === "live" ? (
          <Result
            id="review-live-title"
            className="rio-review-live"
            heading={LIVE_HEADING}
            detail={LIVE_DETAIL}
            announced={announced}
            asLine={asLine}
            body={text}
            clock={clock}
            onEdit={() => {
              setAnnounced(false);
              setPhase("form");
              setStars(savedStars(review?.stars) ?? stars);
              setFieldError("");
            }}
          />
        ) : null}
        {phase === "held" ? (
          <Result
            id="review-held-title"
            className="rio-review-held"
            heading={HELD_HEADING}
            detail={HELD_DETAIL}
            announced={announced}
            asLine={asLine}
            body={text}
            clock={clock}
            onEdit={() => {
              setAnnounced(false);
              setPhase("form");
              setStars(savedStars(review?.stars) ?? stars);
              setFieldError("");
            }}
          />
        ) : null}
        <Footer />
      </main>
    </div>
  );
}

function Result({
  id,
  className,
  heading,
  detail,
  announced,
  asLine,
  body,
  clock,
  onEdit,
}: {
  id: string;
  className: string;
  heading: string;
  detail: string;
  announced: boolean;
  asLine: string;
  body: string;
  clock: string;
  onEdit: () => void;
}) {
  return (
    <section className={className} aria-labelledby={id} role={announced ? "status" : undefined}>
      <h1 id={id} tabIndex={-1}>
        {heading}
      </h1>
      <p className="rio-review-detail">{detail}</p>
      <p className="rio-review-as">{asLine}</p>
      {clock ? (
        <p className="rio-review-pr">
          {clock} <span>self-reported</span>
        </p>
      ) : null}
      <p className="rio-review-body">{body}</p>
      <button type="button" className="rio-secondary" onClick={onEdit}>
        Edit
      </button>
    </section>
  );
}

function Star() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <path d="M12 3.2 14.7 8.7 20.8 9.6 16.4 13.8 17.4 19.8 12 17 6.6 19.8 7.6 13.8 3.2 9.6 9.3 8.7Z" />
    </svg>
  );
}
