"use client";

import { useEffect, useState, type MouseEvent } from "react";
import { readChecks, writeChecks, type CheckKind } from "@/lib/visual-checks";

/** A round check that stays on this date. Visual only. */
export function VisualCheck({
  kind,
  date,
  id,
  label,
}: {
  kind: CheckKind;
  date: string;
  id: string;
  label: string;
}) {
  const [on, setOn] = useState(false);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setOn(readChecks(kind, date)[id] === true);
  }, [kind, date, id]);

  function toggle(event: MouseEvent<HTMLButtonElement>) {
    event.preventDefault();
    event.stopPropagation();
    const next = !on;
    setOn(next);
    const stored = readChecks(kind, date);
    if (next) stored[id] = true;
    else delete stored[id];
    writeChecks(kind, date, stored);
  }

  return (
    <button
      type="button"
      className={on ? "rio-visual-check is-on" : "rio-visual-check"}
      aria-pressed={on}
      aria-label={label}
      onClick={toggle}
    >
      <span aria-hidden="true">{on ? "✓" : ""}</span>
    </button>
  );
}
