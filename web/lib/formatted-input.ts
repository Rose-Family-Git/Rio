/** Shared number and time boxes. Letters never stay. Punctuation is inserted as you type. */

export type FormatKind = "race800" | "pace" | "repClock" | "elapsed" | "integer" | "decimal" | "distance";

export function formatInputMode(kind: FormatKind): "numeric" | "decimal" {
  return kind === "integer" ? "numeric" : "decimal";
}

/** Format `raw` for `kind`. `prev` is the value before this keystroke, used for Backspace over `:` or `.`. */
export function formatInputValue(raw: string, kind: FormatKind, prev = ""): string {
  const next = dropDeletedPunctuation(raw, prev);
  if (kind === "integer") return next.replace(/\D/g, "");
  if (kind === "decimal") return oneDot(next.replace(/[^\d.]/g, ""));
  if (kind === "distance") return distanceValue(next);
  if (kind === "pace") return formatPace(next, prev);
  if (kind === "repClock") return formatRepClock(next, prev);
  if (kind === "elapsed") return keepClock(next, true, 2);
  return formatRace800(next);
}

function dropDeletedPunctuation(raw: string, prev: string): string {
  if (!prev || raw.length >= prev.length) return raw;
  if (prev.includes(":") && !raw.includes(":") && raw.replace(/\D/g, "") === prev.replace(/\D/g, "")) {
    const at = prev.indexOf(":");
    return prev.slice(0, Math.max(0, at - 1)) + prev.slice(at + 1);
  }
  if (prev.includes(".") && !raw.includes(".") && raw.replace(/\D/g, "") === prev.replace(/\D/g, "")) {
    const at = prev.indexOf(".");
    return prev.slice(0, Math.max(0, at - 1)) + prev.slice(at + 1);
  }
  return raw;
}

function formatRace800(raw: string): string {
  const kept = keepClock(raw, true);
  const digits = kept.replace(/\D/g, "").slice(0, 5);
  if (!digits) return "";
  if (digits.length === 1) return digits;
  const minute = digits[0] ?? "";
  const seconds = digits.slice(1, 3);
  const fraction = digits.slice(3);
  const text = `${minute}:${seconds}`;
  return fraction ? `${text}.${fraction}` : text;
}

function formatPace(raw: string, prev = ""): string {
  const kept = keepClock(raw, false, raw.split(":").length > 2 ? 2 : 1);
  const pasted = raw.includes(":") && !prev.includes(":");
  if (pasted && /^\d{1,2}:\d{2}(:\d{2})?$/.test(kept)) return kept;
  const digits = kept.replace(/\D/g, "").slice(0, 4);
  if (digits.length <= 2) return digits;
  if (digits.length === 3) return `${digits[0]}:${digits.slice(1)}`;
  return `${digits.slice(0, 2)}:${digits.slice(2)}`;
}

function formatRepClock(raw: string, prev = ""): string {
  const kept = keepClock(raw, true);
  const pasted = /[:.]/.test(raw) && !/[:.]/.test(prev);
  if (pasted && (/^\d{1,2}:\d{2}(\.\d{1,2})?$/.test(kept) || /^\d{1,2}\.\d{1,2}$/.test(kept))) return kept;
  const digits = kept.replace(/\D/g, "").slice(0, 6);
  if (!digits) return "";
  if (digits.length <= 2) return digits;
  if (digits.length === 3) return `${digits.slice(0, 2)}.${digits.slice(2)}`;
  if (digits.length === 4 && (Number(digits.slice(0, 2)) >= 60 || digits[0] === "1")) {
    return `${digits[0]}:${digits.slice(1, 3)}.${digits.slice(3)}`;
  }
  if (digits.length === 4) return `${digits.slice(0, 2)}.${digits.slice(2)}`;
  if (digits.length === 5) return `${digits[0]}:${digits.slice(1, 3)}.${digits.slice(3)}`;
  return `${digits.slice(0, 2)}:${digits.slice(2, 4)}.${digits.slice(4)}`;
}

function keepClock(raw: string, allowDot: boolean, maxColons = 1): string {
  let out = "";
  let dots = 0;
  let colons = 0;
  for (const char of raw) {
    if (char >= "0" && char <= "9") {
      out += char;
      continue;
    }
    if (char === ":" && colons < maxColons) {
      out += char;
      colons += 1;
      continue;
    }
    if (allowDot && char === "." && dots === 0) {
      out += char;
      dots += 1;
    }
  }
  return out;
}

function oneDot(value: string): string {
  const first = value.indexOf(".");
  if (first === -1) return value;
  return value.slice(0, first + 1) + value.slice(first + 1).replace(/\./g, "");
}

function distanceValue(value: string): string {
  let out = "";
  let dots = 0;
  for (const char of value) {
    if (char >= "0" && char <= "9") {
      out += char;
      continue;
    }
    if (char === "." && dots === 0) {
      out += char;
      dots += 1;
      continue;
    }
    if (char === " " || /[A-Za-z]/.test(char)) out += char;
  }
  return out;
}
