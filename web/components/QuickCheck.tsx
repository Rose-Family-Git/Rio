"use client";

import { useState } from "react";
import { ApiError, api, previewing } from "@/lib/api";
import type { PaceWhy } from "@/lib/types";
import { ErrorText } from "./ErrorText";

/** The pace line when legs or sleep ease today. Exact text. */
export const QUICK_CHECK_PACE = "eased: quick check";

export const QUICK_CHECK_COPY = {
  title: "Quick check",
  prompt: "How does today feel?",
  legs: "Heavy legs",
  sleep: "Poor sleep",
  sick: "Feeling sick",
  fine: "Ready to run",
  medical: "This is not a diagnosis. See a clinician if you are worried.",
  held: "Today stays as written.",
  refused: "This session is already at its lightest version — staying as written.",
  offerPlain: "You can move this session.",
  reset: "Reset to original",
  failed: "That could not be saved.",
} as const;

const ANSWERS = ["legs", "sleep", "sick", "fine"] as const;
const WEEKDAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
const LOCK = "coach_session_locked";
const SMALLER = "smaller_race";

type Answer = (typeof ANSWERS)[number];

type Offer = { day_of_week?: string; to?: string } | null | undefined;

type Stored = {
  answer?: string | null;
  template_id?: string | null;
  from_template?: string | null;
  reason_code?: string | null;
} | null;

type CheckBody = {
  pace_line?: string | null;
  reason_code?: string;
  template_id?: string | null;
  from_template?: string | null;
  offer?: Offer;
};

export function paceAfterCheck(
  pace: PaceWhy | null | undefined,
  line: string | null,
): PaceWhy | null | undefined {
  if (line !== QUICK_CHECK_PACE) return pace;
  if (pace) return { ...pace, line: QUICK_CHECK_PACE };
  return {
    line: QUICK_CHECK_PACE,
    reason_code: "quick_check",
    rule: "quick check",
    input: "",
  };
}

export function offerSentence(day: string | undefined): string {
  if (typeof day === "string" && WEEKDAYS.includes(day)) {
    return `You can move this session to ${day}.`;
  }
  return QUICK_CHECK_COPY.offerPlain;
}

function sameDay(left: string, right: string): boolean {
  const day = left.trim().slice(0, 10);
  return day.length === 10 && day === right.trim().slice(0, 10);
}

function blocked(reasonCodes: string[] | undefined, templateId: string | undefined, race: boolean): boolean {
  if (race) return true;
  const template = (templateId || "").trim();
  if (template === "rr_800_r0_x1" || template.startsWith("rr_")) return true;
  const codes = reasonCodes || [];
  return codes.includes(LOCK) || codes.includes(SMALLER);
}

function easedLine(body: CheckBody): string {
  const title = body.template_id || "today";
  return `Stepped today down one level: ${title}`;
}

export function QuickCheck({
  date,
  today,
  quality,
  templateId,
  reasonCodes,
  race,
  stored,
  onPace,
  onReload,
}: {
  date: string;
  today: string;
  quality: boolean;
  templateId?: string;
  reasonCodes?: string[];
  race?: boolean;
  stored?: Stored;
  onPace: (line: string | null) => void;
  onReload?: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [picked, setPicked] = useState<Answer | "">("");
  const [offer, setOffer] = useState<Offer>(null);
  const open =
    quality &&
    sameDay(date, today) &&
    !blocked(reasonCodes, templateId, race === true) &&
    !previewing();

  if (!open) return null;
  const storedAnswer = stored?.answer;
  const shownPicked = picked || (storedAnswer === "legs" || storedAnswer === "sleep" || storedAnswer === "sick" || storedAnswer === "fine" ? storedAnswer : "");
  const shownNote =
    note ||
    (shownPicked === "legs" || shownPicked === "sleep"
      ? `Stepped today down one level: ${stored?.template_id || templateId || "today"}`
      : shownPicked === "fine"
        ? QUICK_CHECK_COPY.held
        : "");

  async function choose(answer: Answer) {
    if (busy || previewing()) return;
    setBusy(true);
    setError("");
    setOffer(null);
    try {
      const body = (await api.quickCheck(answer)) as CheckBody;
      setPicked(answer);
      if (body.pace_line === QUICK_CHECK_PACE) {
        onPace(QUICK_CHECK_PACE);
        setNote(easedLine(body));
      } else if (body.reason_code === "quick_check_sick") {
        onPace(null);
        setOffer(body.offer ?? null);
        setNote(offerSentence(body.offer?.day_of_week));
      } else if (body.reason_code === "quick_check_refused") {
        onPace(null);
        setNote(QUICK_CHECK_COPY.refused);
      } else {
        onPace(null);
        setNote(QUICK_CHECK_COPY.held);
      }
      onReload?.();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : QUICK_CHECK_COPY.failed);
    } finally {
      setBusy(false);
    }
  }

  async function move() {
    if (!offer?.to || busy) return;
    setBusy(true);
    setError("");
    try {
      await api.moveDay({ date });
      onReload?.();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : QUICK_CHECK_COPY.failed);
    } finally {
      setBusy(false);
    }
  }

  async function reset() {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await api.quickCheckReset();
      setPicked("");
      setNote("");
      setOffer(null);
      onPace(null);
      onReload?.();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : QUICK_CHECK_COPY.failed);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="rio-quick-check" aria-labelledby="quick-check-title">
      <h2 id="quick-check-title">{QUICK_CHECK_COPY.title}</h2>
      <p className="rio-note">{QUICK_CHECK_COPY.prompt}</p>
      <div className="rio-adjust">
        {ANSWERS.map((answer) => (
          <button
            key={answer}
            type="button"
            className="rio-secondary"
            disabled={busy}
            aria-busy={busy}
            aria-pressed={shownPicked === answer}
            onClick={() => void choose(answer)}
          >
            {QUICK_CHECK_COPY[answer]}
          </button>
        ))}
      </div>
      {shownPicked === "sick" ? <p className="rio-medical">{QUICK_CHECK_COPY.medical}</p> : null}
      {shownNote ? <p className="rio-settings-note">{shownNote}</p> : null}
      {offer?.to ? (
        <button type="button" className="rio-secondary" disabled={busy} onClick={() => void move()}>
          Move session to {offer.day_of_week || "another day"}
        </button>
      ) : null}
      {shownPicked ? (
        <button type="button" className="rio-text-link" disabled={busy} onClick={() => void reset()}>
          {QUICK_CHECK_COPY.reset}
        </button>
      ) : null}
      {error ? <ErrorText>{error}</ErrorText> : null}
    </section>
  );
}
