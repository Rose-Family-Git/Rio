import assert from "node:assert/strict";
import test from "node:test";
import { formatInputValue } from "./formatted-input.ts";

test("race800 types 2029 as 2:02.9 and drops letters", () => {
  let value = "";
  for (const digit of ["2", "0", "2", "9"]) {
    value = formatInputValue(value + digit, "race800", value);
  }
  assert.equal(value, "2:02.9");
  assert.equal(formatInputValue("2:02.9abc", "race800", ""), "2:02.9");
  assert.equal(formatInputValue("nope", "race800", ""), "");
});

test("pace types 725 as 7:25", () => {
  let value = "";
  for (const digit of ["7", "2", "5"]) {
    value = formatInputValue(value + digit, "pace", value);
  }
  assert.equal(value, "7:25");
  value = "";
  for (const digit of ["1", "0", "3", "0"]) {
    value = formatInputValue(value + digit, "pace", value);
  }
  assert.equal(value, "10:30");
});

test("repClock types 584 as 58.4 and 1124 as 1:12.4", () => {
  let value = "";
  for (const digit of ["5", "8", "4"]) {
    value = formatInputValue(value + digit, "repClock", value);
  }
  assert.equal(value, "58.4");
  value = "";
  for (const digit of ["1", "1", "2", "4"]) {
    value = formatInputValue(value + digit, "repClock", value);
  }
  assert.equal(value, "1:12.4");
});

test("backspace over a colon removes the digit before it", () => {
  assert.equal(formatInputValue("202", "race800", "2:02"), "0:2");
});

test("integer and decimal stay strict", () => {
  assert.equal(formatInputValue("12a3", "integer", ""), "123");
  assert.equal(formatInputValue("1.2.3", "decimal", ""), "1.23");
});

test("typed clocks keep a colon the runner already entered", () => {
  assert.equal(formatInputValue("2:05.0", "repClock", ""), "2:05.0");
  assert.equal(formatInputValue("1:02:03", "pace", ""), "1:02:03");
  assert.equal(formatInputValue("1500", "pace", ""), "15:00");
});

test("elapsed keeps bare seconds and hour clocks", () => {
  assert.equal(formatInputValue("1500", "elapsed", ""), "1500");
  assert.equal(formatInputValue("720", "elapsed", ""), "720");
  assert.equal(formatInputValue("1:02:03", "elapsed", ""), "1:02:03");
  assert.equal(formatInputValue("1:02:03abc", "elapsed", ""), "1:02:03");
});
