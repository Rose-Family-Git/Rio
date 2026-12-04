/** The public handle. The account name is a different field and is not shown. */

export const USERNAME_HINT =
  "Letters and digits. This is the name that shows. You can change it once every 30 days.";

export function usernameProblem(value: string): string {
  const text = value.trim();
  if (!/^[A-Za-z0-9]{1,40}$/.test(text) || !/[A-Za-z]/.test(text)) {
    return "Use 1 to 40 letters and digits, and include a letter.";
  }
  return "";
}
