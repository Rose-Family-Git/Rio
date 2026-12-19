"use client";

import { useEffect, useId, useRef, useState } from "react";
import { ErrorText } from "./ErrorText";
import { feedbackSurface } from "@/lib/feedback";
import { ApiError, api } from "@/lib/api";
import { inviteExpiry, type TeamInvite } from "@/lib/team-home";

/** One live invite code. Issuing another replaces the previous code. */
export function InviteDialog({
  teamId,
  dateFormat,
  onClose,
}: {
  teamId: string;
  dateFormat: string;
  onClose: () => void;
}) {
  const titleId = useId();
  const closeRef = useRef<HTMLButtonElement>(null);
  const [invite, setInvite] = useState<TeamInvite | null>(null);
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    closeRef.current?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      event.preventDefault();
      onClose();
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = previous;
      document.removeEventListener("keydown", onKey);
    };
  }, [onClose]);

  const issue = () => {
    setBusy(true);
    setProblem("");
    setCopied(false);
    void api
      .issueInvite(teamId)
      .then((next) => setInvite(next))
      .catch((caught: unknown) => {
        setProblem(caught instanceof ApiError ? caught.message : "The invite could not be created.");
      })
      .finally(() => setBusy(false));
  };

  const copy = () => {
    const code = invite?.code || "";
    if (!code || !navigator.clipboard) return;
    void navigator.clipboard.writeText(code).then(
      () => setCopied(true),
      () => setCopied(false),
    );
  };

  return (
    <div className="rio-invite">
      <button type="button" className="rio-invite-backdrop" aria-label="Dismiss invite" onClick={onClose} />
      <div className="rio-invite-panel" role="dialog" aria-modal="true" data-surface={feedbackSurface("choice")} aria-labelledby={titleId} data-testid="invite-dialog">
        <h2 id={titleId}>Invite an athlete</h2>
        <p className="rio-note">The athlete confirms they are 18 or older when they join. A new code replaces the last one.</p>
        {invite?.code ? (
          <>
            <p className="rio-invite-code" data-testid="invite-code">
              {invite.code}
            </p>
            <p className="rio-note">Expires {inviteExpiry(invite.expires_at, dateFormat)}</p>
            <button type="button" className="rio-secondary" onClick={copy}>
              {copied ? "Copied" : "Copy code"}
            </button>
          </>
        ) : null}
        <ErrorText>{problem}</ErrorText>
        <div className="rio-invite-actions">
          <button type="button" className="rio-secondary" onClick={onClose} ref={closeRef}>
            Close
          </button>
          <button type="button" className="rio-primary" disabled={busy} onClick={issue}>
            {invite ? "New code" : "Create invite code"}
          </button>
        </div>
      </div>
    </div>
  );
}
