/** Strip characters a number or time box should not keep. */

export type NumericKind = "integer" | "decimal" | "clock" | "distance";

const DISTANCE_UNIT = /[A-Za-z]/;

/** Digits only, one dot, clock punctuation, or distance units the parser already accepts. */
export function sanitizeNumeric(value: string, kind: NumericKind): string {
  if (kind === "integer") return value.replace(/\D/g, "");
  if (kind === "decimal") return oneDot(value.replace(/[^\d.]/g, ""));
  if (kind === "clock") return clockValue(value);
  return distanceValue(value);
}

export function numericInputMode(kind: NumericKind): "numeric" | "decimal" {
  return kind === "integer" ? "numeric" : "decimal";
}

function oneDot(value: string): string {
  const first = value.indexOf(".");
  if (first === -1) return value;
  return value.slice(0, first + 1) + value.slice(first + 1).replace(/\./g, "");
}

function clockValue(value: string): string {
  let out = "";
  let dots = 0;
  let colons = 0;
  for (const char of value) {
    if (char >= "0" && char <= "9") {
      out += char;
      continue;
    }
    if (char === ":" && colons < 2) {
      out += char;
      colons += 1;
      continue;
    }
    if (char === "." && dots === 0) {
      out += char;
      dots += 1;
    }
  }
  return out;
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
    if (char === " " || DISTANCE_UNIT.test(char)) out += char;
  }
  return out;
}
