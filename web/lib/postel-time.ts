/** Postel's law for one typed time.

Accept a clock, seconds, or a short unit phrase. Send one canonical string
the strict clock reader and the result boxes already store. `readClock`
stays strict: `1:75` is still not a time, and this file does not rewrite
a string that reader would keep as written.

No model. No score, probability, or readiness.
*/

export type PostelTime = {
  seconds: number;
  /** A clock when the runner wrote minutes. Seconds when they wrote seconds. */
  text: string;
  kind: "clock" | "seconds";
};

const CLOCK = /^(\d+):(\d{1,2})(?:\.(\d+))?$/;
const HMS = /^(\d+):(\d{1,2}):(\d{1,2})(?:\.(\d+))?$/;
const MINUTE_WORDS =
  /^(\d+)\s*(?:m|min|mins|minute|minutes)\s*(\d{1,2})(?:\.(\d+))?\s*(?:s|sec|secs|second|seconds)?$/i;
const MINUTES_ONLY = /^(\d+)\s*(?:m|min|mins|minute|minutes)$/i;
const SECOND_WORDS = /^(\d+(?:\.\d+)?)\s*(?:s|sec|secs|second|seconds)$/i;
const BARE = /^(\d+(?:\.\d+)?)$/;

/** One time, or null when the text is not one. Blank is null. */
export function postelTime(raw: string): PostelTime | null {
  const text = raw.trim();
  if (!text) return null;
  const hms = HMS.exec(text);
  if (hms) return finishHms(hms[1] ?? "", hms[2] ?? "", hms[3] ?? "", hms[4] ?? "");
  const clock = CLOCK.exec(text);
  if (clock) return finishClock(clock[1] ?? "", clock[2] ?? "", clock[3] ?? "");
  const words = MINUTE_WORDS.exec(text);
  if (words) return finishClock(words[1] ?? "", words[2] ?? "", words[3] ?? "");
  const minutes = MINUTES_ONLY.exec(text);
  if (minutes) return finishClock(minutes[1] ?? "", "0", "");
  const seconds = SECOND_WORDS.exec(text) || BARE.exec(text);
  if (seconds) return finishSeconds(seconds[1] ?? "");
  return null;
}

/** Blank stays blank. A readable time becomes the canonical string. Anything else is null. */
export function postelOutbound(raw: string): string | null {
  const text = raw.trim();
  if (!text) return "";
  const read = postelTime(text);
  return read ? read.text : null;
}

/** The seconds string a rep box stores. A clock becomes seconds. */
export function postelSecondsToken(raw: string): string | null {
  const read = postelTime(raw);
  if (!read) return null;
  return formatSeconds(read.seconds);
}

/** Whole seconds, for a log that stores an integer. A fraction rounds to the nearest second. */
export function postelWholeSeconds(raw: string): number | null {
  const read = postelTime(raw);
  if (!read || !Number.isFinite(read.seconds) || read.seconds <= 0) return null;
  const whole = Math.round(read.seconds);
  if (!Number.isSafeInteger(whole) || whole <= 0) return null;
  return whole;
}

/** An 800 written as seconds, such as 122s, becomes m:ss. Ten minutes and over stay out. */
export function secondsToClock(total: number): string | null {
  if (!(total > 0) || total >= 600) return null;
  return formatClock(total);
}

/** A keystroke that is not part of a time is ignored. A paste is trimmed. */
export function acceptPostelKey(current: string, next: string): string {
  if (next === "") return "";
  const text = next.trim();
  if (text === "") return "";
  if (postelTime(text) || isTyping(text)) return text;
  return current;
}

function finishHms(hoursText: string, minutesText: string, secondsText: string, fraction: string): PostelTime | null {
  const hours = Number(hoursText);
  const minutes = Number(minutesText);
  const seconds = Number(secondsText);
  if (!Number.isInteger(hours) || hours < 0) return null;
  if (!Number.isInteger(minutes) || minutes >= 60) return null;
  if (!Number.isInteger(seconds) || seconds >= 60) return null;
  const total = hours * 3600 + minutes * 60 + seconds + fractionValue(fraction);
  if (!Number.isFinite(total) || total <= 0) return null;
  const rounded = roundHundredths(total);
  if (!(rounded > 0)) return null;
  return { seconds: rounded, text: formatHms(rounded), kind: "clock" };
}

function finishClock(minutes: string, secondsText: string, fraction: string): PostelTime | null {
  if (!secondsText) return null;
  const seconds = Number(secondsText);
  if (!Number.isInteger(seconds) || seconds >= 60) return null;
  const total = Number(minutes) * 60 + seconds + fractionValue(fraction);
  if (!Number.isFinite(total) || total <= 0) return null;
  const rounded = roundHundredths(total);
  if (!(rounded > 0)) return null;
  return { seconds: rounded, text: formatClock(rounded), kind: "clock" };
}

function finishSeconds(body: string): PostelTime | null {
  const number = Number(body);
  if (!Number.isFinite(number) || number <= 0) return null;
  const rounded = roundHundredths(number);
  if (!(rounded > 0)) return null;
  return { seconds: rounded, text: formatSeconds(rounded), kind: "seconds" };
}

function fractionValue(fraction: string): number {
  if (!fraction) return 0;
  return Number(`0.${fraction}`);
}

function roundHundredths(total: number): number {
  return Math.round(total * 100) / 100;
}

function formatSeconds(rounded: number): string {
  return String(rounded);
}

function formatClock(total: number): string {
  const hundredths = Math.round(total * 100);
  const minutes = Math.floor(hundredths / 6000);
  const remain = hundredths % 6000;
  const seconds = Math.floor(remain / 100);
  const frac = remain % 100;
  const base = `${minutes}:${String(seconds).padStart(2, "0")}`;
  if (frac === 0) return base;
  return `${base}.${String(frac).padStart(2, "0").replace(/0$/, "")}`;
}

function formatHms(total: number): string {
  const hundredths = Math.round(total * 100);
  const hours = Math.floor(hundredths / 360000);
  const remainHours = hundredths % 360000;
  const minutes = Math.floor(remainHours / 6000);
  const remain = remainHours % 6000;
  const seconds = Math.floor(remain / 100);
  const frac = remain % 100;
  const base = `${hours}:${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`;
  if (frac === 0) return base;
  return `${base}.${String(frac).padStart(2, "0").replace(/0$/, "")}`;
}

function isTyping(text: string): boolean {
  if (/^\d*\.?\d*$/.test(text)) return true;
  if (/^\d+:\d{0,2}(?:\.\d*)?$/.test(text)) return true;
  if (/^\d+:\d{0,2}:\d{0,2}(?:\.\d*)?$/.test(text)) return true;
  if (/^\d+\s*(?:m|mi|min|mins|minu|minut|minute|minutes)?\s*\d{0,2}(?:\.\d*)?\s*(?:s|se|sec|secs|seco|secon|second|seconds)?$/i.test(text)) {
    return true;
  }
  if (/^\d+(?:\.\d*)?\s*(?:s|se|sec|secs|seco|secon|second|seconds)?$/i.test(text)) return true;
  return false;
}
