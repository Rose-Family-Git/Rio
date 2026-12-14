"use client";

import { CoachDialog } from "./CoachDialog";
import { COPY } from "@/lib/coach-dialogs";

/**
 * Team name, invite codes, and team-wide exercises and events.
 * The teams table has no name column, so the name is the Team heading.
 */
export function TeamSettings({
  athleteCount,
  onClose,
  onInvite,
  onAssign,
  onAddEvent,
}: {
  athleteCount: number;
  onClose: () => void;
  onInvite: () => void;
  onAssign: () => void;
  onAddEvent: () => void;
}) {
  const empty = athleteCount === 0;
  return (
    <CoachDialog title="Team settings" testId="team-settings" onClose={onClose}>
      <label className="rio-stack" htmlFor="team-name">
        Team name
        <input id="team-name" value={COPY.teamName} readOnly />
      </label>
      <p className="rio-mark-label">Invite codes</p>
      <p className="rio-note">{COPY.newCode}</p>
      <button type="button" className="rio-secondary" onClick={onInvite}>
        Create invite code
      </button>
      <p className="rio-mark-label">Exercises</p>
      <p className="rio-note">{COPY.exerciseLead}</p>
      {empty ? <p className="rio-empty">{COPY.noAthletes}</p> : null}
      <button type="button" className="rio-secondary" disabled={empty} onClick={onAssign}>
        Assign for the team
      </button>
      <p className="rio-mark-label">Races and events</p>
      <p className="rio-note">{COPY.mainPendingNote}</p>
      <p className="rio-note">{COPY.eventStored}</p>
      <button type="button" className="rio-secondary" disabled={empty} onClick={onAddEvent}>
        Add for the team
      </button>
      <div className="rio-invite-actions">
        <button type="button" className="rio-secondary" onClick={onClose}>
          {COPY.close}
        </button>
      </div>
    </CoachDialog>
  );
}
