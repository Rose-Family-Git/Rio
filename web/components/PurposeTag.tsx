import { purposeWord } from "@/lib/session";

/** Build, Recover, or Sharpen. The server picks the word. */
export function PurposeTag({ purpose }: { purpose?: string | null }) {
  const word = purposeWord(purpose);
  if (!word) return null;
  return <p className="rio-purpose">{word}</p>;
}
