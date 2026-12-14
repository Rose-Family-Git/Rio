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
  legs: "Legs",
  sleep: "Sleep",
  sick: "Sick",
  fine: "Fine",
  medical: "This is not a diagnosis. See a clinician if you are worried.",
  held: "Today stays as written.",
  offerPlain: "You can move this session.",
  failed: "That could not be saved.",
} as const;

const ANSWERS = ["legs", "sleep", "sick", "fine"] as const;
const WEEKDAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
const LOCK = "coach_session_locked";
const SMALLER = "smaller_race";

type Answer = (typeof ANSWERS)[number];

type Offer = { day_of_week?: string } | null | undefined;

type CheckBody = {
  pace_line?: string | null;
  reason_code?: string;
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

export function QuickCheck({
  date,
  today,
  quality,
  templateId,
  reasonCodes,
  race,
  onPace,
}: {
  date: string;
  today: string;
  quality: boolean;
  templateId?: string;
  reasonCodes?: string[];
  race?: boolean;
  onPace: (line: string | null) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const open =
    quality &&
    sameDay(date, today) &&
    !blocked(reasonCodes, templateId, race === true) &&
    !previewing();
  if (!open) return null;

  async function choose(answer: Answer) {
    if (busy || previewing()) return;
    setBusy(true);
    setError("");
    try {
      const body = (await api.quickCheck(answer)) as CheckBody;
      if (body.pace_line === QUICK_CHECK_PACE) {
        onPace(QUICK_CHECK_PACE);
        setNote("");
      } else if (body.reason_code === "quick_check_sick") {
        onPace(null);
        setNote(offerSentence(body.offer?.day_of_week));
      } else {
        onPace(null);
        setNote(QUICK_CHECK_COPY.held);
      }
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
            onClick={() => void choose(answer)}
          >
            {QUICK_CHECK_COPY[answer]}
          </button>
        ))}
      </div>
      <p className="rio-medical">{QUICK_CHECK_COPY.medical}</p>
      {note ? <p className="rio-settings-note">{note}</p> : null}
      {error ? <ErrorText>{error}</ErrorText> : null}
    </section>
  );
}
