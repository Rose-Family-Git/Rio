/** First paint for About. The session cookie is HttpOnly, so only the server can see it. */

export const ABOUT_SESSION_COOKIE = "rio_hosted";

export type AboutAuthStatus = "loading" | "in" | "out" | "unreachable";

/**
 * True when the cookie is an opaque rio1. session id.
 * Same shape as the hosted session check: prefix rio1., length strictly between 8 and 200.
 */
export function aboutHostedSession(value: string | undefined | null): boolean {
  return typeof value === "string" && value.startsWith("rio1.") && value.length > 8 && value.length < 200;
}

/**
 * The app nav stays for a hosted cookie until the session read says out.
 * A signed-in read keeps it. A visit with no cookie keeps the public bar while loading.
 */
export function aboutAppNav(hosted: boolean, status: AboutAuthStatus): boolean {
  if (status === "in") return true;
  if (status === "out") return false;
  return hosted;
}

/** Create account and Sign in stay on a signed-out visit, including while that visit is still loading. */
export function aboutSignupPrompts(hosted: boolean, status: AboutAuthStatus, hasAthlete: boolean): boolean {
  if (hasAthlete) return false;
  return !aboutAppNav(hosted, status);
}
