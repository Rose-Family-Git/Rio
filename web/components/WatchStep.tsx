"use client";

import { notFound, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useAuth } from "@/lib/auth";
import { WATCH_BRANDS } from "@/lib/watch-brands";
import {
  EASY_PACE_HREF,
  NO_WATCH_HREF,
  SIGN_IN_HREF,
  beginWatchConnect,
  loadWatchGate,
  writeWatchSeen,
  type WatchGate,
} from "@/lib/watch-step";
import { ErrorText } from "./ErrorText";
import { Footer } from "./Footer";
import { Nav } from "./Nav";
import { PageSkeleton } from "./PageSkeleton";
import { WatchChecklist } from "./WatchChecklist";
import "./watch-step.css";

export function WatchStep() {
  const router = useRouter();
  const { status, athlete } = useAuth();
  const [gate, setGate] = useState<WatchGate | "pending">("pending");

  useEffect(() => {
    if (status === "loading") return;
    let live = true;
    void loadWatchGate(athlete?.id ?? "", status === "in").then((next) => {
      if (live) setGate(next);
    });
    return () => {
      live = false;
    };
  }, [status, athlete?.id]);

  useEffect(() => {
    if (gate === "easy") router.replace(EASY_PACE_HREF);
    if (gate === "sign-in") router.replace(SIGN_IN_HREF);
  }, [gate, router]);

  if (gate === "missing") notFound();
  if (gate !== "show" || !athlete) return <PageSkeleton pageClass="page-plain page-watch" />;
  return <WatchChooser athleteId={athlete.id} />;
}

function WatchChooser({ athleteId }: { athleteId: string }) {
  const router = useRouter();
  const left = useRef(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [brandId, setBrandId] = useState("");
  const chosen = WATCH_BRANDS.find((brand) => brand.id === brandId) ?? null;

  function leave(href: typeof EASY_PACE_HREF | typeof NO_WATCH_HREF) {
    left.current = true;
    writeWatchSeen(athleteId);
    if (href === EASY_PACE_HREF) router.replace(href);
    else router.push(href);
  }

  async function choose() {
    if (busy || left.current) return;
    setBusy(true);
    setError("");
    const result = await beginWatchConnect();
    if (left.current) return;
    if ("href" in result) {
      window.location.assign(result.href);
      return;
    }
    setError(result.message);
    setBusy(false);
  }

  return (
    <div className="page-plain page-watch">
      <Nav />
      <main>
        <section className="rio-watch">
          <h1>Which watch?</h1>
          {chosen ? (
            <WatchChecklist
              brand={chosen}
              busy={busy}
              onConnect={() => void choose()}
              onUpload={() => leave(NO_WATCH_HREF)}
              onBack={() => {
                if (busy || left.current) return;
                setBrandId("");
                setError("");
              }}
            />
          ) : (
            <div className="rio-watch-grid">
              {WATCH_BRANDS.map((brand) => (
                <button key={brand.id} type="button" className="rio-watch-tile" disabled={busy} onClick={() => setBrandId(brand.id)}>
                  {brand.label}
                </button>
              ))}
            </div>
          )}
          <div className="rio-watch-actions">
            <button type="button" className="rio-secondary" onClick={() => leave(NO_WATCH_HREF)}>
              No watch
            </button>
            <button type="button" className="rio-primary" onClick={() => leave(EASY_PACE_HREF)}>
              Skip
            </button>
          </div>
          {error ? (
            <div className="rio-watch-error">
              <ErrorText>{error}</ErrorText>
            </div>
          ) : null}
        </section>
        <Footer />
      </main>
    </div>
  );
}
