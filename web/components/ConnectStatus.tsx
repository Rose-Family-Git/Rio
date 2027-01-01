"use client";

import { useEffect, useRef, useState } from "react";
import { useAuth } from "@/lib/auth";
import { intervalsPoll, intervalsTestSync } from "@/lib/intervals-client";
import {
  type ConnectSnapshot,
  STRAVA_ONLY_WARNING,
  applyPoll,
  nextPollMs,
  pollPhase,
  statusLine,
  testSyncLabel,
} from "@/lib/intervals-status";
import "./intervals-panel.css";

export function ConnectStatus({
  connected,
  connecting,
  problem,
  warning = "",
  onConnected,
  onConfigured,
}: {
  connected: boolean;
  connecting: boolean;
  problem: string;
  warning?: string;
  onConnected: (connected: boolean) => void;
  onConfigured: (open: boolean) => void;
}) {
  const [polled, setPolled] = useState<{ snap: ConnectSnapshot; forConnected: boolean } | null>(null);
  const [detail, setDetail] = useState("");
  const [wait, setWait] = useState(0);
  const [busy, setBusy] = useState(false);
  const [pulse, setPulse] = useState(0);
  const { athlete } = useAuth();
  const onConnectedRef = useRef(onConnected);
  const onConfiguredRef = useRef(onConfigured);
  const current = polled && polled.forConnected === connected ? polled.snap : null;
  const configured = current ? current.configured : true;
  const live = current && current.configured ? current : null;
  const lineConnected = live ? live.connected : connected;
  const warningLine = warningText(current, warning);

  useEffect(() => {
    onConnectedRef.current = onConnected;
    onConfiguredRef.current = onConfigured;
  }, [onConnected, onConfigured]);

  useEffect(() => {
    if (wait <= 0) return;
    const id = window.setTimeout(() => setWait((left) => (left > 0 ? left - 1 : 0)), 1000);
    return () => window.clearTimeout(id);
  }, [wait]);

  useEffect(() => {
    if (athlete?.intervals_configured === false) return;
    let stopped = false;
    let timer = 0;
    let steadyPolls = 0;
    let latest = seed(connected, problem, warning);

    async function run() {
      if (stopped || document.hidden) return;
      const result = await intervalsPoll();
      if (stopped) return;
      latest = applyPoll(latest, result.status, result.body);
      setPolled({ snap: latest, forConnected: connected });
      if (latest.configured && latest.connected !== connected) onConnectedRef.current(latest.connected);
      onConfiguredRef.current(latest.configured);
      if (latest.sync === "paused" && latest.wait && latest.wait > 0) {
        setWait((left) => (latest.wait && latest.wait > left ? latest.wait : left));
      }
      const phase = pollPhase(latest, connecting);
      const delay = nextPollMs(phase, steadyPolls, false);
      if (phase === "syncing" || phase === "connecting") steadyPolls = 0;
      else steadyPolls += 1;
      if (delay != null && !stopped) timer = window.setTimeout(() => void run(), delay);
    }

    function onVisibility() {
      window.clearTimeout(timer);
      if (document.hidden) return;
      steadyPolls = 0;
      void run();
    }

    document.addEventListener("visibilitychange", onVisibility);
    void run();
    return () => {
      stopped = true;
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [connected, connecting, problem, warning, pulse, athlete?.intervals_configured]);

  async function testSync() {
    if (busy || wait > 0) return;
    setBusy(true);
    setDetail("");
    try {
      const result = await intervalsTestSync();
      if (result.ok) {
        setWait(0);
        setPulse((value) => value + 1);
        return;
      }
      if (result.wait > 0) {
        setWait(result.wait);
        return;
      }
      setDetail(result.detail);
    } finally {
      setBusy(false);
    }
  }

  if (!configured) return null;
  const line = statusLine({
    configured: true,
    connected: lineConnected,
    connecting,
    sync: current?.sync,
    lastSync: current?.lastSync,
    problem: detail || live?.problem || problem,
  });

  return (
    <div className="rio-connect-status-block">
      {warningLine ? <p className="rio-settings-note">{warningLine}</p> : null}
      {line ? (
        <p key={line} className="rio-settings-note rio-connect-status" aria-live="polite">
          {line}
        </p>
      ) : null}
      {lineConnected && !connecting ? (
        <button
          type="button"
          className="rio-settings-button rio-test-sync"
          disabled={busy || wait > 0}
          onClick={() => void testSync()}
        >
          {testSyncLabel(wait)}
        </button>
      ) : null}
    </div>
  );
}

function seed(connected: boolean, problem: string, warning: string): ConnectSnapshot {
  return { configured: true, connected, problem, ...notice(warning) };
}

function notice(warning: string): { stravaOnly?: true; warning?: string } {
  if (warning !== STRAVA_ONLY_WARNING) return {};
  return { stravaOnly: true, warning };
}

function warningText(current: ConnectSnapshot | null, warning: string): string {
  if (current?.stravaOnly && current.warning === STRAVA_ONLY_WARNING) return current.warning;
  if (!current && warning === STRAVA_ONLY_WARNING) return warning;
  return "";
}
