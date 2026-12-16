"use client";

import { useState } from "react";
import { ApiError } from "@/lib/api";
import { INTERVALS_CONNECT } from "@/lib/activity-source";
import { intervalsConnect, intervalsDisconnect, intervalsMessage } from "@/lib/intervals-client";
import { ConnectStatus } from "./ConnectStatus";
import { ErrorText } from "./ErrorText";
import "./intervals-panel.css";

const CONNECT_FAIL = "Intervals.icu could not be connected.";
const DISCONNECT_FAIL = "Intervals.icu could not be disconnected.";

export function IntervalsPanel({
  connected,
  problem,
  warning = "",
  onConnected,
}: {
  connected: boolean;
  problem: string;
  warning?: string;
  onConnected: (connected: boolean) => void;
}) {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [guardOpen, setGuardOpen] = useState(true);

  async function connect() {
    setBusy(true);
    setNote("");
    try {
      const url = await intervalsConnect();
      window.location.assign(url);
    } catch (caught) {
      const message = caught instanceof ApiError ? caught.message : CONNECT_FAIL;
      setNote(intervalsMessage(message, CONNECT_FAIL));
      setBusy(false);
    }
  }

  async function disconnect() {
    setBusy(true);
    setNote("");
    try {
      onConnected(await intervalsDisconnect());
    } catch (caught) {
      const message = caught instanceof ApiError ? caught.message : DISCONNECT_FAIL;
      setNote(intervalsMessage(message, DISCONNECT_FAIL));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="rio-intervals-panel">
      <ConnectStatus
        connected={connected}
        connecting={busy && !connected}
        problem={problem}
        warning={warning}
        onConnected={onConnected}
        onConfigured={setGuardOpen}
      />
      {guardOpen && connected ? (
        <button type="button" className="rio-settings-button" disabled={busy} onClick={() => void disconnect()}>
          Disconnect
        </button>
      ) : null}
      {guardOpen && !connected ? (
        <button type="button" className="rio-intervals-connect" disabled={busy} onClick={() => void connect()}>
          {INTERVALS_CONNECT}
        </button>
      ) : null}
      {note ? <ErrorText>{note}</ErrorText> : null}
    </div>
  );
}
