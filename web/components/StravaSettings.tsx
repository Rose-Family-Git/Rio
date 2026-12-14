"use client";

import { useEffect, useState } from "react";
import { ApiError, api } from "@/lib/api";
import type { StravaStatus } from "@/lib/types";
import { ErrorText } from "./ErrorText";

export function StravaPanel({ flag, offerConnect = true }: { flag: string; offerConnect?: boolean }) {
  const [status, setStatus] = useState<StravaStatus | null>(null);
  const [problem, setProblem] = useState(flag === "error" ? "Strava could not be connected." : "");
  const [flash, setFlash] = useState("");
  const [busy, setBusy] = useState(false);

  async function load() {
    try {
      setStatus(await api.stravaStatus());
    } catch (caught) {
      setProblem(caught instanceof ApiError ? caught.message : "Strava could not be reached.");
    }
  }

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load();
  }, []);

  async function disconnect() {
    setBusy(true);
    setProblem("");
    setFlash("");
    try {
      await api.stravaDisconnect();
      await load();
    } catch (caught) {
      setProblem(caught instanceof ApiError ? caught.message : "Strava could not be disconnected.");
    } finally {
      setBusy(false);
    }
  }

  async function connect() {
    setBusy(true);
    setProblem("");
    setFlash("");
    try {
      const body = await api.stravaConnect();
      if (body.url) {
        window.location.assign(body.url);
        return;
      }
      setProblem("Strava could not be connected.");
    } catch (caught) {
      setProblem(caught instanceof ApiError ? caught.message : "Strava could not be connected.");
    } finally {
      setBusy(false);
    }
  }

  async function importHistory() {
    setBusy(true);
    setProblem("");
    setFlash("");
    try {
      const outcome = await api.stravaSync("all");
      if (outcome.notice) {
        setProblem(outcome.notice);
        return;
      }
      const count = typeof outcome.count === "number" ? outcome.count : 0;
      setFlash(count === 1 ? "Imported 1 run." : `Imported ${count} runs.`);
      await load();
    } catch (caught) {
      setProblem(caught instanceof ApiError ? caught.message : "Strava could not be reached.");
    } finally {
      setBusy(false);
    }
  }

  const name = status?.athlete_name?.trim() || "Strava athlete";

  return (
    <>
      {status && !status.configured ? <p className="rio-note">Strava is not set up on this server yet.</p> : null}
      {status?.configured ? (
        <>
          <p className="rio-note">Strava data is only visible to you.</p>
          {status.connected ? (
            <>
              <p className="rio-settings-note">Connected as {name}.</p>
              <p className="rio-note">Import full history pulls every stored run. Activity only syncs recent ones.</p>
              <button type="button" className="rio-settings-button" disabled={busy} onClick={() => void importHistory()}>
                Import full history
              </button>
              <button type="button" className="rio-settings-button" disabled={busy} onClick={() => void disconnect()}>
                Disconnect
              </button>
            </>
          ) : offerConnect ? (
            <button type="button" className="rio-primary rio-strava-connect" disabled={busy} onClick={() => void connect()}>
              Connect with Strava
            </button>
          ) : null}
        </>
      ) : null}
      {flash ? <p className="rio-settings-flash">{flash}</p> : null}
      {problem ? <ErrorText>{problem}</ErrorText> : null}
    </>
  );
}
