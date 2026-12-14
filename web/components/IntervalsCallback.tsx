"use client";

import { useLayoutEffect, useState } from "react";
import { ApiError, api } from "@/lib/api";
import { ErrorText } from "./ErrorText";
import {
  CALLBACK_PATH,
  COPY,
  presentFailure,
  presentSuccess,
  releaseCallbackQuery,
  takeCallbackQuery,
  type CallbackView,
} from "@/lib/intervals-callback";

export function IntervalsCallback() {
  const [view, setView] = useState<CallbackView>({ kind: "working" });

  useLayoutEffect(() => {
    const query = takeCallbackQuery(window.location.search);
    window.history.replaceState({}, "", CALLBACK_PATH);
    let live = true;
    void api
      .intervalsCallback(query.code, query.state, query.error)
      .then((body) => {
        if (live) setView(presentSuccess(body));
      })
      .catch((caught: unknown) => {
        if (!live) return;
        if (caught instanceof ApiError) setView(presentFailure(caught.status, caught.message));
        else setView(presentFailure(0, ""));
      })
      .finally(() => {
        if (live) releaseCallbackQuery();
      });
    return () => {
      live = false;
    };
  }, []);

  if (view.kind === "working") {
    return (
      <div className="rio-loading">
        <main>
          <p className="rio-wait">{COPY.working}</p>
        </main>
      </div>
    );
  }
  if (view.kind === "missing") {
    return (
      <div className="rio-loading">
        <main>
          <h1>{COPY.missing}</h1>
        </main>
      </div>
    );
  }
  if (view.kind === "connected") {
    return (
      <div className="rio-loading">
        <main>
          <h1>{COPY.connected}</h1>
        </main>
      </div>
    );
  }
  return (
    <div className="rio-loading">
      <main>
        <ErrorText>{view.message}</ErrorText>
      </main>
    </div>
  );
}
