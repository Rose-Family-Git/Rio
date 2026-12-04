"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { ApiError, afterSignIn, api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { destinationAfterSignIn, warmDestinationReads } from "@/lib/enter";
import { GOOGLE_FAILED, googleNoncePair } from "@/lib/google-auth";

const SCRIPT = "https://accounts.google.com/gsi/client";

type CredentialResponse = { credential?: string };

type PromptMoment = {
  isNotDisplayed: () => boolean;
};

type GoogleId = {
  initialize: (config: {
    client_id: string;
    callback: (response: CredentialResponse) => void;
    nonce: string;
    auto_select: boolean;
    use_fedcm_for_prompt: boolean;
  }) => void;
  prompt: (momentListener?: (notification: PromptMoment) => void) => void;
  cancel: () => void;
};

declare global {
  interface Window {
    google?: { accounts?: { id?: GoogleId } };
  }
}

function loadGsi(): Promise<void> {
  const ready = window.google?.accounts?.id;
  if (ready) return Promise.resolve();
  const found = document.querySelector(`script[src="${SCRIPT}"]`);
  if (found) {
    return new Promise((resolve, reject) => {
      found.addEventListener("load", () => resolve(), { once: true });
      found.addEventListener("error", () => reject(new Error("gis")), { once: true });
    });
  }
  return new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = SCRIPT;
    script.async = true;
    script.onload = () => resolve();
    script.onerror = () => reject(new Error("gis"));
    document.head.appendChild(script);
  });
}

export function GoogleMark() {
  return (
    <svg className="rio-google-mark" width="18" height="18" viewBox="0 0 18 18" aria-hidden="true">
      <path fill="#4285F4" d="M17.64 9.2c0-.637-.057-1.251-.164-1.84H9v3.481h4.844a4.14 4.14 0 0 1-1.796 2.716v2.259h2.908c1.702-1.567 2.684-3.875 2.684-6.615z" />
      <path fill="#34A853" d="M9 18c2.43 0 4.467-.806 5.956-2.184l-2.908-2.259c-.806.54-1.837.86-3.048.86-2.344 0-4.328-1.584-5.036-3.711H.957v2.332A8.997 8.997 0 0 0 9 18z" />
      <path fill="#FBBC05" d="M3.964 10.706A5.41 5.41 0 0 1 3.682 9c0-.593.102-1.17.282-1.706V4.962H.957A8.996 8.996 0 0 0 0 9c0 1.452.348 2.827.957 4.038l3.007-2.332z" />
      <path fill="#EA4335" d="M9 3.58c1.321 0 2.508.454 3.44 1.345l2.582-2.58C13.463.891 11.426 0 9 0A8.997 8.997 0 0 0 .957 4.962L3.964 7.294C4.672 5.163 6.656 3.58 9 3.58z" />
    </svg>
  );
}

/** Local Continue with Google. Google's script loads only after a tap. */
export function GoogleIdentityButton({
  clientId,
  onError,
  onFail,
}: {
  clientId: string;
  onError: (message: string) => void;
  onFail: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const router = useRouter();
  const { refresh } = useAuth();
  const onErrorRef = useRef(onError);
  const onFailRef = useRef(onFail);
  const live = useRef(true);

  useEffect(() => {
    onErrorRef.current = onError;
    onFailRef.current = onFail;
  }, [onError, onFail]);

  useEffect(() => {
    live.current = true;
    return () => {
      live.current = false;
      window.google?.accounts?.id?.cancel();
    };
  }, []);

  async function start() {
    setBusy(true);
    onError("");
    try {
      const pair = await googleNoncePair();
      if (!live.current) return;
      await loadGsi();
      const gis = window.google?.accounts?.id;
      if (!live.current) return;
      if (!gis) throw new Error("gis");
      gis.initialize({
        client_id: clientId,
        nonce: pair.hashed,
        auto_select: false,
        use_fedcm_for_prompt: false,
        callback: (response) => {
          const token = response.credential || "";
          if (!token) {
            onErrorRef.current(GOOGLE_FAILED);
            return;
          }
          void (async () => {
            try {
              await api.googleIdToken(token, pair.raw);
              warmDestinationReads();
              const signedIn = await refresh();
              const stuck = afterSignIn(signedIn);
              if (stuck) {
                onErrorRef.current(stuck);
                return;
              }
              router.replace(await destinationAfterSignIn(signedIn!));
            } catch (caught) {
              onErrorRef.current(caught instanceof ApiError ? caught.message : GOOGLE_FAILED);
            }
          })();
        },
      });
      gis.prompt((notification) => {
        if (!live.current) return;
        if (notification.isNotDisplayed()) onFailRef.current();
      });
    } catch {
      if (live.current) onFailRef.current();
    } finally {
      if (live.current) setBusy(false);
    }
  }

  return (
    <button type="button" className="rio-secondary rio-google" onClick={() => void start()} disabled={busy}>
      <GoogleMark />
      Continue with Google
    </button>
  );
}
