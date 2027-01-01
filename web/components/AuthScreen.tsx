"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { AuthBackdrop } from "./AuthBackdrop";
import { Footer, PhotoCredit } from "./Footer";
import { ApiError, afterSignIn, api, confirmOnce, termsRequired } from "@/lib/api";
import { signInNotice } from "@/lib/sign-in-notes";
import { UNCONFIRMED } from "@/lib/auth-copy";
import { authField } from "@/lib/auth-field";
import { confirmFromLocation, confirmRead } from "@/lib/confirm-link";
import { destinationAfterSignIn, warmDestinationReads } from "@/lib/enter";
import type { Athlete } from "@/lib/types";
import { JoinTeam } from "./JoinTeam";
import { GoogleIdentityButton } from "./GoogleIdentityButton";
import {
  GOOGLE_BUTTON_NOTE,
  GOOGLE_START_FAILED,
  googleAuthEnabled,
  googleAuthorizeUrl,
  googleClientId,
  googleGisHost,
} from "@/lib/google-auth";
import { passwordResetEnabled, showForgotPassword } from "@/lib/password-reset";
import { recoveryReady, type RecoveryLink } from "@/lib/reset-link";
import { useAuth } from "@/lib/auth";
import { ErrorText } from "./ErrorText";
import {
  LOAD_TOO_LONG,
  OPENING_LABEL,
  SIGNING_IN_LABEL,
  isWrongPassword,
} from "@/lib/sign-in-loading";
import { AUTH_HARD_TIMEOUT_MS, AUTH_WAKE_HINT, AUTH_WAKE_HINT_MS, useLoadDeadline, useSlowFlag } from "@/lib/skeleton";
import { USERNAME_HINT, usernameProblem } from "@/lib/username";
import { LEGAL_VERSION, TERMS_ERROR } from "@/lib/legal";
import { TermsCheck } from "./TermsCheck";
import { TermsGate } from "./TermsGate";
import { needsTerms } from "@/lib/legal";

const SIGNUP_FAILED = "The account could not be created.";
const RESET_INVALID = "That reset link is no longer valid.";
const SIGNUP_THANKS_KEY = "rio-signup-thanks";

function PasswordField({
  id,
  name,
  autoComplete,
  value,
  onChange,
  describedBy,
  invalid,
}: {
  id: string;
  name: string;
  autoComplete: string;
  value: string;
  onChange: (value: string) => void;
  describedBy?: string;
  invalid?: boolean;
}) {
  const [shown, setShown] = useState(false);
  return (
    <div className="rio-password">
      <input
        id={id}
        name={name}
        type={shown ? "text" : "password"}
        autoComplete={autoComplete}
        aria-describedby={[describedBy, invalid ? `${id}-error` : ""].filter(Boolean).join(" ") || undefined}
        aria-invalid={invalid || undefined}
        value={value}
        onChange={(event) => onChange(event.target.value)}
      />
      <button
        type="button"
        className="rio-eye"
        aria-label={shown ? "Hide password" : "Show password"}
        onClick={() => setShown((current) => !current)}
      >
        <Eye open={shown} />
      </button>
    </div>
  );
}

function Eye({ open }: { open: boolean }) {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true">
      <path
        d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6S2 12 2 12z"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.7"
      />
      <circle cx="12" cy="12" r="2.6" fill="none" stroke="currentColor" strokeWidth="1.7" />
      {open ? <path d="M4 5l16 14" stroke="currentColor" strokeWidth="1.7" /> : null}
    </svg>
  );
}

function FieldError({ id, message }: { id: string; message: string }) {
  if (!message) return null;
  return (
    <div id={id} className="rio-auth-field-error">
      <ErrorText>{message}</ErrorText>
    </div>
  );
}

function TryAgain({ onRetry }: { onRetry: () => void }) {
  return (
    <div className="rio-load-error">
      <ErrorText>{LOAD_TOO_LONG}</ErrorText>
      <button type="button" className="rio-primary" onClick={onRetry}>
        Try again
      </button>
    </div>
  );
}

function ResendConfirmation({
  email,
  onEmailProblem,
}: {
  email: string;
  onEmailProblem?: (message: string) => void;
}) {
  const [note, setNote] = useState("");
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);

  async function send() {
    const mail = emailProblem(email);
    if (mail) {
      if (onEmailProblem) onEmailProblem(mail);
      else setProblem(mail);
      return;
    }
    setBusy(true);
    setProblem("");
    setNote("");
    try {
      const sent = await api.resend(email.trim());
      setNote(sent.message || "If that address still needs confirmation, we sent another email.");
    } catch (caught) {
      setProblem(caught instanceof ApiError ? caught.message : "The confirmation email could not be sent.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      {note ? <p className="rio-settings-note">{note}</p> : null}
      {problem ? <ErrorText>{problem}</ErrorText> : null}
      <button type="button" className="rio-text-link" onClick={() => void send()} disabled={busy}>
        Resend confirmation email
      </button>
    </>
  );
}

function emailProblem(email: string): string {
  const text = email.trim();
  if (!text || text.split("@").length !== 2 || !text.split("@")[1]?.includes(".")) {
    return "Enter an email address.";
  }
  return "";
}

function signInProblem(email: string, password: string): string {
  return emailProblem(email) || (password ? "" : "Email or password does not match.");
}

function createProblem(name: string, email: string, password: string, username: string): string {
  if (!name.trim() || !/[A-Za-z]/.test(name)) return "Enter a name.";
  const mail = emailProblem(email);
  if (mail) return mail;
  if (password.length < 8) return "Use at least 8 characters.";
  const handle = usernameProblem(username);
  if (handle) return handle;
  return "";
}

function GoogleMark() {
  return (
    <svg className="rio-google-mark" width="18" height="18" viewBox="0 0 18 18" aria-hidden="true">
      <path fill="#4285F4" d="M17.64 9.2c0-.637-.057-1.251-.164-1.84H9v3.481h4.844a4.14 4.14 0 0 1-1.796 2.716v2.259h2.908c1.702-1.567 2.684-3.875 2.684-6.615z" />
      <path fill="#34A853" d="M9 18c2.43 0 4.467-.806 5.956-2.184l-2.908-2.259c-.806.54-1.837.86-3.048.86-2.344 0-4.328-1.584-5.036-3.711H.957v2.332A8.997 8.997 0 0 0 9 18z" />
      <path fill="#FBBC05" d="M3.964 10.706A5.41 5.41 0 0 1 3.682 9c0-.593.102-1.17.282-1.706V4.962H.957A8.996 8.996 0 0 0 0 9c0 1.452.348 2.827.957 4.038l3.007-2.332z" />
      <path fill="#EA4335" d="M9 3.58c1.321 0 2.508.454 3.44 1.345l2.582-2.58C13.463.891 11.426 0 9 0A8.997 8.997 0 0 0 .957 4.962L3.964 7.294C4.672 5.163 6.656 3.58 9 3.58z" />
    </svg>
  );
}

function GoogleContinue({
  onError,
  onPhase,
}: {
  onError: (message: string) => void;
  onPhase?: (phase: "submitting" | "opening") => void;
}) {
  const enabled = googleAuthEnabled();
  const clientId = googleClientId();
  // RIO's own button first. Google's script loads only after a tap on an
  // authorized host. Other hosts start the Supabase redirect on that same tap.
  const [gis, setGis] = useState(false);
  const [busy, setBusy] = useState(false);

  if (!enabled) return null;

  async function startRedirect() {
    setBusy(true);
    onPhase?.("submitting");
    onError("");
    try {
      const started = await api.googleStart();
      const url = googleAuthorizeUrl(started.url || "");
      if (!url) {
        onError(GOOGLE_START_FAILED);
        setBusy(false);
        return;
      }
      window.location.assign(url);
    } catch (caught) {
      onError(caught instanceof ApiError ? caught.message : GOOGLE_START_FAILED);
      setBusy(false);
    }
  }

  function onPick() {
    onError("");
    if (clientId !== "" && googleGisHost(window.location.hostname)) {
      setGis(true);
      return;
    }
    void startRedirect();
  }

  return (
    <>
      {gis ? (
        <GoogleIdentityButton
          clientId={clientId}
          onError={onError}
          onPhase={onPhase}
          onFail={() => {
            setGis(false);
            void startRedirect();
          }}
        />
      ) : (
        <button type="button" className="rio-secondary rio-google" onClick={onPick} disabled={busy}>
          <GoogleMark />
          Continue with Google
        </button>
      )}
      <p className="rio-settings-note rio-google-privacy">
        {GOOGLE_BUTTON_NOTE.split("Privacy Policy")[0]}
        <Link href="/privacy">Privacy Policy</Link>
        {GOOGLE_BUTTON_NOTE.split("Privacy Policy")[1]}
      </p>
      <p className="rio-auth-or">or</p>
    </>
  );
}

function AuthFrame({
  title,
  subtitle,
  error,
  notice,
  children,
  cardRef,
  cardClass,
}: {
  title: string;
  subtitle?: string;
  error?: string;
  notice?: string;
  children: React.ReactNode;
  cardRef?: React.Ref<HTMLDivElement>;
  cardClass?: string;
}) {
  return (
    <main className="auth-screen">
      <AuthBackdrop />
      <div className={cardClass ? `rio-auth-card ${cardClass}` : "rio-auth-card"} ref={cardRef}>
        <header className="rio-auth-hero">
          <p className="rio-synthetic">RIO</p>
          <h1>{title}</h1>
          {subtitle ? <p className="rio-range">{subtitle}</p> : null}
        </header>
        {notice ? <p className="rio-settings-note">{notice}</p> : null}
        {error ? <ErrorText>{error}</ErrorText> : null}
        {children}
      </div>
      <PhotoCredit>Photo by Steve Pancrate on Pexels</PhotoCredit>
      <p className="rio-auth-about">
        <Link href="/about">About</Link>
      </p>
      <Footer onPhoto />
    </main>
  );
}

function OpeningLine() {
  return (
    <div className="rio-opening" role="status" aria-live="polite">
      <span className="rio-spin" aria-hidden="true" />
      <p className="rio-wait">{OPENING_LABEL}</p>
    </div>
  );
}

type AuthPhase = "form" | "submitting" | "opening" | "team" | "stuck";

export function SignInScreen() {
  const router = useRouter();
  const { status, athlete, refresh } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [phase, setPhase] = useState<AuthPhase>("form");
  const [mismatch, setMismatch] = useState(false);
  const [shake, setShake] = useState(0);
  const [forgot, setForgot] = useState(false);
  const [unconfigured, setUnconfigured] = useState(false);
  const handoff = useRef(false);
  const epoch = useRef(0);
  const card = useRef<HTMLDivElement>(null);
  const [gate, setGate] = useState(false);
  const pending = phase === "submitting" || phase === "opening";
  const waking = useSlowFlag(pending, AUTH_WAKE_HINT_MS);
  const giveUp = useCallback(() => {
    epoch.current += 1;
    setPhase("stuck");
  }, []);
  useLoadDeadline(pending, giveUp, AUTH_HARD_TIMEOUT_MS);

  useEffect(() => {
    const note = new URLSearchParams(window.location.search).get("note");
    const text = signInNotice(note);
    // eslint-disable-next-line react-hooks/set-state-in-effect
    if (text) setNotice(text);
  }, []);

  useEffect(() => {
    const node = card.current;
    if (!node || shake === 0) return;
    node.classList.remove("is-shake");
    void node.offsetWidth;
    node.classList.add("is-shake");
  }, [shake]);

  useEffect(() => {
    if (handoff.current || status !== "in" || !athlete || phase === "stuck") return;
    if (needsTerms(athlete)) return;
    const id = epoch.current;
    let live = true;
    void destinationAfterSignIn(athlete)
      .then((path) => {
        if (live && epoch.current === id) router.replace(path);
      })
      .catch((caught) => {
        if (!live || epoch.current !== id) return;
        if (termsRequired(caught) || needsTerms(athlete)) {
          setGate(true);
          return;
        }
        router.replace("/home");
      });
    return () => {
      live = false;
    };
  }, [status, athlete, router, phase]);

  function fail(message: string) {
    const wrong = isWrongPassword(message);
    setPhase("form");
    setError(message);
    setMismatch(wrong);
    if (wrong) setShake((current) => current + 1);
  }

  function onAuthError(message: string) {
    if (!message) {
      setError("");
      setMismatch(false);
      return;
    }
    fail(message);
  }

  function retry() {
    epoch.current += 1;
    const id = epoch.current;
    handoff.current = false;
    setError("");
    setMismatch(false);
    if (status === "in" && athlete) {
      if (needsTerms(athlete)) {
        setGate(true);
        setPhase("form");
        return;
      }
      setPhase("opening");
      void destinationAfterSignIn(athlete)
        .then((path) => {
          if (epoch.current === id) router.replace(path);
        })
        .catch((caught) => {
          if (epoch.current !== id) return;
          if (termsRequired(caught) || needsTerms(athlete)) {
            setGate(true);
            setPhase("form");
            return;
          }
          router.replace("/home");
        });
      return;
    }
    setPhase("form");
  }

  useEffect(() => {
    let live = true;
    void api.accountMode().then((body) => {
      if (!live) return;
      setForgot(showForgotPassword(body.mode));
      setUnconfigured(body.mode === "unconfigured");
    }).catch(() => {
      if (!live) return;
      setForgot(false);
      setUnconfigured(false);
    });
    return () => {
      live = false;
    };
  }, []);

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    const problem = signInProblem(email, password);
    if (problem) {
      setError(problem);
      setMismatch(false);
      return;
    }
    const id = ++epoch.current;
    setPhase("submitting");
    setError("");
    setMismatch(false);
    try {
      await api.signIn(email, password);
      handoff.current = true;
      const signedIn = await refresh();
      const stuck = afterSignIn(signedIn);
      if (stuck) {
        handoff.current = false;
        setError(stuck);
        setPhase("form");
        setMismatch(false);
        return;
      }
      warmDestinationReads(signedIn);
      if (needsTerms(signedIn)) {
        setGate(true);
        setPhase("form");
        return;
      }
      setPhase("opening");
      const path = await destinationAfterSignIn(signedIn!);
      router.replace(path);
    } catch (caught) {
      handoff.current = false;
      if (epoch.current !== id) return;
      if (termsRequired(caught)) {
        setGate(true);
        setPhase("form");
        return;
      }
      fail(caught instanceof ApiError ? caught.message : "Something went wrong. Try again.");
    }
  }

  if (gate || (status === "in" && needsTerms(athlete))) {
    return <TermsGate />;
  }

  const opening = phase === "opening";
  const title = phase === "form" && !opening ? "Log in" : SIGNING_IN_LABEL;
  const placed = authField(error);
  const emailError = placed === "email" ? error : "";
  const passwordError = placed === "password" ? error : "";
  const banner = placed ? "" : error;

  return (
    <AuthFrame
      title={title}
      subtitle={opening || phase !== "form" ? undefined : googleAuthEnabled() ? "Use Google, or your email and password." : "Use your email and password."}
      error={opening || phase === "stuck" ? "" : banner}
      notice={notice}
      cardRef={card}
      cardClass={mismatch ? "is-mismatch" : undefined}
    >
      {unconfigured ? (
        <div className="rio-setup-card">
          <p className="rio-mark-label">Accounts aren&apos;t set up yet</p>
          <p className="rio-note">Sign-in will open here after accounts are connected.</p>
        </div>
      ) : null}
      {phase === "stuck" ? (
        <TryAgain onRetry={retry} />
      ) : opening ? (
        <OpeningLine />
      ) : (
      <>
      <GoogleContinue onError={onAuthError} onPhase={setPhase} />
      <form onSubmit={onSubmit} noValidate>
        <div className="rio-auth-field">
          <label htmlFor="email">Email</label>
          <input
            id="email"
            name="email"
            type="email" autoComplete="email"
            aria-invalid={mismatch || Boolean(emailError) || undefined}
            aria-describedby={emailError ? "email-error" : undefined}
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
          <FieldError id="email-error" message={emailError} />
        </div>
        <div className="rio-auth-field">
          <label htmlFor="password">Password</label>
          <PasswordField
            id="password"
            name="password"
            autoComplete="current-password"
            value={password}
            onChange={setPassword}
            invalid={mismatch || Boolean(passwordError)}
          />
          <FieldError id="password-error" message={passwordError} />
        </div>
        <button className="rio-primary" type="submit" disabled={phase === "submitting"} aria-busy={phase === "submitting"}>
          {phase === "submitting" ? (
            <>
              <span className="rio-spin" aria-hidden="true" />
              {SIGNING_IN_LABEL}
            </>
          ) : (
            "Log in"
          )}
        </button>
        {phase === "submitting" && waking ? <p className="rio-wait">{AUTH_WAKE_HINT}</p> : null}
      </form>
      {forgot ? (
        <Link className="rio-text-link" href="/forgot-password">
          Forgot password?
        </Link>
      ) : null}
      {error === UNCONFIRMED ? (
        <ResendConfirmation
          email={email}
          onEmailProblem={(message) => {
            setError(message);
            setMismatch(false);
          }}
        />
      ) : null}
      <Link className="rio-secondary" href="/create-account">
        Create account
      </Link>
      </>
      )}
    </AuthFrame>
  );
}

export function CreateAccountScreen({ teams = false }: { teams?: boolean }) {
  const router = useRouter();
  const { refresh } = useAuth();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [username, setUsername] = useState("");
  const [agreed, setAgreed] = useState(false);
  const [termsError, setTermsError] = useState("");
  const [error, setError] = useState("");
  const [phase, setPhase] = useState<AuthPhase>("form");
  const [localFile, setLocalFile] = useState(false);
  const epoch = useRef(0);
  const signedUp = useRef<Athlete | null>(null);
  const giveUp = useCallback(() => {
    epoch.current += 1;
    setPhase("stuck");
  }, []);
  useLoadDeadline(phase === "submitting" || phase === "opening", giveUp, AUTH_HARD_TIMEOUT_MS);

  useEffect(() => {
    let live = true;
    void api.accountsHosted().then((hosted) => {
      if (live) setLocalFile(!hosted);
    });
    return () => {
      live = false;
    };
  }, []);

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    const problem = createProblem(name, email, password, username);
    if (problem) {
      setError(problem);
      return;
    }
    if (!agreed) {
      setTermsError(TERMS_ERROR);
      setError("");
      return;
    }
    const id = ++epoch.current;
    setPhase("submitting");
    setError("");
    setTermsError("");
    try {
      const created = await api.signUp(name, email, password, username, true, LEGAL_VERSION);
      if (epoch.current !== id) return;
      if (created.confirm) {
        window.sessionStorage.setItem(SIGNUP_THANKS_KEY, email.trim());
        router.replace("/create-account/thanks");
        return;
      }
      const signedIn = await refresh();
      if (epoch.current !== id) return;
      if (!signedIn) {
        setPhase("form");
        setError(SIGNUP_FAILED);
        return;
      }
      warmDestinationReads(signedIn);
      if (created.needs_username) {
        router.replace("/username");
        return;
      }
      if (teams) {
        signedUp.current = signedIn;
        setPhase("team");
        return;
      }
      setPhase("opening");
      const path = await destinationAfterSignIn(signedIn);
      if (epoch.current !== id) return;
      router.replace(path);
    } catch (caught) {
      if (epoch.current !== id) return;
      setPhase("form");
      setError(caught instanceof ApiError ? caught.message : SIGNUP_FAILED);
    }
  }

  async function continueAfterTeam() {
    const who = signedUp.current;
    if (!who) {
      router.replace("/home");
      return;
    }
    setPhase("opening");
    const path = await destinationAfterSignIn(who);
    router.replace(path);
  }

  const placed = phase === "form" ? authField(error) : "";
  const nameError = placed === "name" ? error : "";
  const emailError = placed === "email" ? error : "";
  const passwordError = placed === "password" ? error : "";
  const usernameError = placed === "username" ? error : "";
  const banner = placed ? "" : phase === "form" ? error : "";

  return (
    <AuthFrame
      title={phase === "form" ? "Create account" : phase === "team" ? "Join a team" : SIGNING_IN_LABEL}
      subtitle={phase === "team" ? "You can also do this later in Settings." : undefined}
      error={banner}
    >
      {phase === "team" ? (
        <JoinTeam onJoined={() => void continueAfterTeam()} onSkip={() => void continueAfterTeam()} />
      ) : phase === "stuck" ? (
        <TryAgain
          onRetry={() => {
            epoch.current += 1;
            setPhase("form");
          }}
        />
      ) : phase === "opening" ? (
        <OpeningLine />
      ) : (
        <>
          <GoogleContinue
            onError={(message) => {
              if (!message) {
                setError("");
                return;
              }
              setPhase("form");
              setError(message);
            }}
            onPhase={setPhase}
          />
          <form onSubmit={onSubmit} noValidate>
            <div className="rio-auth-field">
              <label htmlFor="name">Name</label>
              <input
                id="name"
                name="name"
                autoComplete="name"
                aria-invalid={Boolean(nameError) || undefined}
                aria-describedby={nameError ? "name-error" : undefined}
                value={name}
                onChange={(event) => setName(event.target.value)}
              />
              <FieldError id="name-error" message={nameError} />
            </div>
            <div className="rio-auth-field">
              <label htmlFor="email">Email</label>
              <input
                id="email"
                name="email"
                type="email" autoComplete="email"
                aria-invalid={Boolean(emailError) || undefined}
                aria-describedby={emailError ? "email-error" : undefined}
                value={email}
                onChange={(event) => setEmail(event.target.value)}
              />
              <FieldError id="email-error" message={emailError} />
            </div>
            <div className="rio-auth-field">
              <label htmlFor="password">Password</label>
              <PasswordField
                id="password"
                name="password"
                autoComplete="new-password"
                describedBy="password-hint"
                value={password}
                onChange={setPassword}
                invalid={Boolean(passwordError)}
              />
              <FieldError id="password-error" message={passwordError} />
              <p className="rio-field-hint" id="password-hint">At least 8 characters.</p>
            </div>
            <div className="rio-auth-field">
              <label htmlFor="username">Username</label>
              <input
                id="username"
                name="username"
                autoComplete="username"
                aria-invalid={Boolean(usernameError) || undefined}
                aria-describedby={usernameError ? "username-error username-hint" : "username-hint"}
                value={username}
                onChange={(event) => setUsername(event.target.value)}
              />
              <FieldError id="username-error" message={usernameError} />
              <p className="rio-field-hint" id="username-hint">{USERNAME_HINT}</p>
            </div>
            <TermsCheck
              id="create-terms"
              checked={agreed}
              error={termsError}
              onChange={(next) => {
                setAgreed(next);
                if (next) setTermsError("");
              }}
            />
            <button className="rio-primary" type="submit" disabled={phase === "submitting"} aria-busy={phase === "submitting"}>
              {phase === "submitting" ? (
                <>
                  <span className="rio-spin" aria-hidden="true" />
                  {SIGNING_IN_LABEL}
                </>
              ) : (
                "Create account"
              )}
            </button>
          </form>
          {localFile ? <p className="rio-settings-note">First name is enough. Saved on this machine.</p> : null}
          <Link className="rio-secondary" href="/sign-in">
            Back to log in
          </Link>
        </>
      )}
    </AuthFrame>
  );
}

export function ThanksScreen({ teams = false }: { teams?: boolean }) {
  const [email, setEmail] = useState("");

  useEffect(() => {
    // The address is written by the signup form in this tab. It is not on the URL.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setEmail(window.sessionStorage.getItem(SIGNUP_THANKS_KEY) || "");
  }, []);

  return (
    <AuthFrame title="Thank you" subtitle="Confirm your email, then log in.">
      <p className="rio-settings-note">
        {email
          ? `We sent a confirmation link to ${email}. Open it, then log in.`
          : "We sent a confirmation link. Open it, then log in."}
      </p>
      {email ? <ResendConfirmation email={email} /> : null}
      {teams ? (
        <p className="rio-settings-note">After you log in, you can join a team from Settings.</p>
      ) : null}
      <Link className="rio-primary" href="/sign-in">
        Back to log in
      </Link>
    </AuthFrame>
  );
}

export function ForgotScreen() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    if (!passwordResetEnabled()) {
      router.replace("/sign-in");
      return;
    }
    let live = true;
    void api.accountMode().then((body) => {
      if (!live) return;
      if (!showForgotPassword(body.mode)) router.replace("/sign-in");
      else setReady(true);
    }).catch(() => {
      if (live) router.replace("/sign-in");
    });
    return () => {
      live = false;
    };
  }, [router]);

  if (!ready) return <p className="rio-wait rio-auth-wait">Loading</p>;

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    const problem = emailProblem(email);
    if (problem) {
      setError(problem);
      setNote("");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const sent = await api.forgot(email);
      setNote(sent.message || "Check your email for the reset link.");
    } catch (caught) {
      setNote("");
      setError(caught instanceof ApiError ? caught.message : "The reset email could not be sent.");
    } finally {
      setBusy(false);
    }
  }

  const emailError = authField(error) === "email" ? error : "";
  const banner = emailError ? "" : error;

  return (
    <AuthFrame title="Forgot password" subtitle="We will email you a reset link." error={banner}>
      {note ? <p className="rio-settings-note">{note}</p> : null}
      <form onSubmit={onSubmit} noValidate>
        <div className="rio-auth-field">
          <label htmlFor="email">Email</label>
          <input
            id="email"
            name="email"
            type="email" autoComplete="email"
            aria-invalid={Boolean(emailError) || undefined}
            aria-describedby={emailError ? "email-error" : undefined}
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
          <FieldError id="email-error" message={emailError} />
        </div>
        <button className="rio-primary" type="submit" disabled={busy}>
          Send reset email
        </button>
      </form>
      {error === UNCONFIRMED ? (
        <ResendConfirmation
          email={email}
          onEmailProblem={(message) => {
            setError(message);
            setNote("");
          }}
        />
      ) : null}
      <Link className="rio-secondary" href="/sign-in">
        Back to log in
      </Link>
    </AuthFrame>
  );
}

export function ResetScreen({ link }: { link: RecoveryLink }) {
  const router = useRouter();
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const ready = recoveryReady(link);

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    if (!ready) {
      setError(RESET_INVALID);
      return;
    }
    if (password.length < 8) {
      setError("Use at least 8 characters.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await api.reset({
        token: link.token,
        password,
        access_token: link.token ? "" : link.accessToken,
        refresh_token: link.token ? "" : link.refreshToken,
        type: link.type,
      });
      router.replace("/sign-in?note=password-updated");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : RESET_INVALID);
    } finally {
      setBusy(false);
    }
  }

  const passwordError = authField(error) === "password" ? error : "";
  const banner = passwordError ? "" : error || (ready ? "" : RESET_INVALID);

  return (
    <AuthFrame title="New password" error={banner}>
      <form onSubmit={onSubmit} noValidate>
        <div className="rio-auth-field">
          <label htmlFor="password">New password</label>
          <PasswordField
            id="password"
            name="password"
            autoComplete="new-password"
            value={password}
            onChange={setPassword}
            invalid={Boolean(passwordError)}
          />
          <FieldError id="password-error" message={passwordError} />
        </div>
        <button className="rio-primary" type="submit" disabled={busy || !ready}>
          Save password
        </button>
      </form>
      {!ready || error === RESET_INVALID ? (
        <Link className="rio-secondary" href="/forgot-password">
          Send a new reset email
        </Link>
      ) : null}
    </AuthFrame>
  );
}

const CONFIRM_KEY = "rio-confirm-result";

type ConfirmView = { body: string; error: boolean; refreshed: boolean };

function keepConfirm(view: ConfirmView) {
  try {
    sessionStorage.setItem(CONFIRM_KEY, JSON.stringify(view));
  } catch {
    /* A blocked store still shows the sentence in this render. */
  }
  window.history.replaceState({}, "", "/confirm");
}

function keptConfirm(): ConfirmView | null {
  try {
    const raw = sessionStorage.getItem(CONFIRM_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<ConfirmView>;
    if (typeof parsed.body !== "string" || typeof parsed.error !== "boolean") return null;
    return { body: parsed.body, error: parsed.error, refreshed: parsed.refreshed === true };
  } catch {
    return null;
  }
}

export function ConfirmScreen() {
  const [view, setView] = useState<ConfirmView | null>(null);

  useEffect(() => {
    const link = confirmFromLocation(window.location.search, window.location.hash);
    const read = confirmRead(link);
    if (read === "recovery") {
      window.location.replace("/update-password" + window.location.search + window.location.hash);
      return;
    }
    const show = (next: ConfirmView) => {
      keepConfirm(next);
      setView(next);
    };
    if (read === "missing") {
      // A stripped link remounts this page. The sentence from that link stays.
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setView(
        keptConfirm() ?? {
          body: "Open the link in the email we sent you. It brings you back here.",
          error: false,
          refreshed: false,
        },
      );
      return;
    }
    if (read === "rate") {
      show({
        body: "Too many attempts. Wait a few minutes and try again.",
        error: true,
        refreshed: false,
      });
      return;
    }
    if (read !== "ready") {
      show({ body: "That confirmation link is no longer valid.", error: true, refreshed: false });
      return;
    }
    let live = true;
    void confirmOnce(link)
      .then((saved) => {
        if (!live) return;
        show({
          body: saved.message || "Email confirmed. You can log in.",
          error: false,
          refreshed: saved.refreshed === true,
        });
      })
      .catch((caught: unknown) => {
        if (!live) return;
        show({
          body: caught instanceof ApiError ? caught.message : "That confirmation link is no longer valid.",
          error: true,
          refreshed: false,
        });
      });
    return () => {
      live = false;
    };
  }, []);

  if (!view) return <p className="rio-wait rio-auth-wait">Loading</p>;
  return (
    <AuthFrame title="Confirm email" error={view.error ? view.body : ""} notice={view.error ? "" : view.body}>
      {view.refreshed ? (
        <Link className="rio-secondary" href="/settings">
          Back to Settings
        </Link>
      ) : null}
      <Link className="rio-primary" href="/sign-in">
        Log in
      </Link>
    </AuthFrame>
  );
}
