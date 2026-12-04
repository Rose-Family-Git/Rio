"use client";

import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { ApiError, apiBase } from "@/lib/api";
import { ErrorText } from "./ErrorText";
import { Footer } from "./Footer";
import { Nav } from "./Nav";

export function UnsubscribeView() {
  const params = useSearchParams();
  const userId = params.get("u") || "";
  const signature = params.get("s") || "";
  const [note, setNote] = useState("Working");
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let live = true;
    const query = new URLSearchParams({ u: userId, s: signature });
    fetch(`${apiBase()}/email/unsubscribe?${query}`, {
      method: "GET",
      credentials: "omit",
      headers: { Accept: "application/json" },
    })
      .then(async (response) => {
        const body = (await response.json().catch(() => ({}))) as { detail?: string; ok?: boolean };
        if (!response.ok) {
          throw new ApiError(response.status, body.detail || "This unsubscribe link is not valid.");
        }
        if (live) {
          setFailed(false);
          setNote("You are unsubscribed from the weekly email.");
        }
      })
      .catch((caught) => {
        if (!live) return;
        setFailed(true);
        setNote(caught instanceof ApiError ? caught.message : "This unsubscribe link is not valid.");
      });
    return () => {
      live = false;
    };
  }, [userId, signature]);

  return (
    <div className="page-settings rio-v3">
      <Nav />
      <main>
        <header className="rio-hero">
          <h1>Unsubscribe</h1>
        </header>
        {failed ? <ErrorText>{note}</ErrorText> : <p className="rio-settings-note">{note}</p>}
        <Footer />
      </main>
    </div>
  );
}
