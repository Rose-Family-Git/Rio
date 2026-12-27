import assert from "node:assert/strict";
import test from "node:test";
import { numericInputMode, sanitizeNumeric } from "./numeric-input.ts";

test("sanitizeNumeric keeps the characters each kind allows", () => {
  assert.equal(sanitizeNumeric("12abc", "integer"), "12");
  assert.equal(sanitizeNumeric("abc", "integer"), "");
  assert.equal(sanitizeNumeric("7.2.1", "decimal"), "7.21");
  assert.equal(sanitizeNumeric("1:32.4", "clock"), "1:32.4");
  assert.equal(sanitizeNumeric("1:2:3", "clock"), "1:2:3");
  assert.equal(sanitizeNumeric("12abc", "clock"), "12");
  assert.equal(sanitizeNumeric("3 mi", "distance"), "3 mi");
  assert.equal(sanitizeNumeric("5k", "distance"), "5k");
  assert.equal(sanitizeNumeric("800m", "distance"), "800m");
  assert.equal(sanitizeNumeric("12abc", "distance"), "12abc");
  assert.equal(numericInputMode("integer"), "numeric");
  assert.equal(numericInputMode("clock"), "decimal");
  assert.equal(numericInputMode("decimal"), "decimal");
  assert.equal(numericInputMode("distance"), "decimal");
});
