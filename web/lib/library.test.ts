import assert from "node:assert/strict";
import test from "node:test";
import { LIBRARY_PAGE, capacityClass, countLabel, focusPurposeWord, libraryGroups, libraryPage } from "./library.ts";

test("one workout stays singular", () => {
  assert.equal(countLabel(0), "0 workouts");
  assert.equal(countLabel(1), "1 workout");
  assert.equal(countLabel(82), "82 workouts");
});

test("a capacity pill keeps the family token, including underscores", () => {
  assert.equal(capacityClass("aerobic"), "rio-lib-cap rio-cap rio-cap-aerobic");
  assert.equal(capacityClass("speed_endurance"), "rio-lib-cap rio-cap rio-cap-speed_endurance");
  assert.equal(capacityClass("Aerobic Power!"), "rio-lib-cap rio-cap rio-cap-aerobicpower");
  assert.equal(capacityClass(""), "rio-lib-cap rio-cap");
});

test("workouts group by capacity for jump links", () => {
  const groups = libraryGroups(
    [
      { capacity: "Aerobic" },
      { capacity: "Aerobic" },
      { capacity: "Speed endurance" },
      { capacity: "" },
    ],
    (row) => row.capacity,
  );
  assert.deepEqual(
    groups.map((group) => [group.id, group.name, group.rows.length]),
    [
      ["lib-aerobic", "Aerobic", 2],
      ["lib-speed-endurance", "Speed endurance", 1],
      ["lib-group", "—", 1],
    ],
  );
});

test("a capacity that reappears later stays in the same group", () => {
  const groups = libraryGroups(
    [
      { capacity: "Anaerobic" },
      { capacity: "Aerobic" },
      { capacity: "Anaerobic" },
      { capacity: "Threshold" },
    ],
    (row) => row.capacity,
  );
  assert.deepEqual(
    groups.map((group) => [group.id, group.name, group.rows.length]),
    [
      ["lib-aerobic", "Aerobic", 1],
      ["lib-anaerobic", "Anaerobic", 2],
      ["lib-threshold", "Threshold", 1],
    ],
  );
});

test("the library first page is twenty workouts", () => {
  const rows = Array.from({ length: 25 }, (_, index) => index);
  assert.equal(LIBRARY_PAGE, 20);
  assert.deepEqual(libraryPage(rows, LIBRARY_PAGE), rows.slice(0, 20));
  assert.deepEqual(libraryPage(rows, 40), rows);
  assert.deepEqual(libraryPage(rows, 0), []);
});

test("focus purpose words stay build recover sharpen", () => {
  assert.equal(focusPurposeWord("build"), "Build");
  assert.equal(focusPurposeWord("recover"), "Recover");
  assert.equal(focusPurposeWord("sharpen"), "Sharpen");
  assert.equal(focusPurposeWord("other"), "");
});
