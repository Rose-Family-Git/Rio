import { UNCONFIRMED } from "./auth-copy.ts";
import { WRONG_PASSWORD } from "./sign-in-loading.ts";

/** The control an existing auth sentence belongs under. Empty means the card banner. */
export type AuthFieldName = "name" | "email" | "password" | "username";

const NAME = new Set(["Enter a name."]);

const EMAIL = new Set([
  "Enter an email address.",
  "An account with that email already exists.",
  UNCONFIRMED,
]);

const PASSWORD = new Set(["Use at least 8 characters.", WRONG_PASSWORD]);

const USERNAME = new Set([
  "Use 1 to 40 letters and digits, and include a letter.",
  "That username is not available.",
  "A username could not be saved.",
]);

/** Cooldown copy from the username flow. The date on the end changes. */
const USERNAME_LATER = "You can change your username again";

export function authField(message: string): AuthFieldName | "" {
  if (NAME.has(message)) return "name";
  if (EMAIL.has(message)) return "email";
  if (PASSWORD.has(message)) return "password";
  if (USERNAME.has(message) || message.startsWith(USERNAME_LATER)) return "username";
  return "";
}
