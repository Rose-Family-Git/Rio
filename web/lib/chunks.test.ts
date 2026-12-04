import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { CHUNK_SIZE, chunkItems } from "./chunks.ts";
import { prepFor } from "./session.ts";

test("lists split into groups of four and keep their order", () => {
  assert.equal(CHUNK_SIZE, 4);
  assert.deepEqual(chunkItems([]), []);
  assert.deepEqual(chunkItems(["a", "b", "c", "d"]), [["a", "b", "c", "d"]]);
  assert.deepEqual(
    chunkItems(["a", "b", "c", "d", "e"]),
    [
      ["a", "b", "c", "d"],
      ["e"],
    ],
  );
  assert.deepEqual(chunkItems([1, 2, 3], 2), [[1, 2], [3]]);
  assert.deepEqual(chunkItems([1, 2], 0), [[1, 2]]);
});

test("warm-up, cool-down, and core lists chunk at four", () => {
  const full = prepFor({ template_id: "se_400_r90_x6", day_of_week: "Tuesday", reason_codes: ["phase_4"] });
  const warm = full.find((block) => block.title === "Warm-up");
  const cool = full.find((block) => block.title === "Cool-down");
  const core = full.find((block) => block.title === "Core");
  assert.deepEqual(
    (warm?.groups || []).map((group) => chunkItems(group).map((chunk) => chunk.length)),
    [
      [4, 2],
      [4, 1],
      [1],
    ],
  );
  assert.deepEqual(chunkItems(cool?.groups?.[0] || []).map((chunk) => chunk.length), [4, 3]);
  assert.deepEqual(chunkItems(core?.groups?.[0] || []).map((chunk) => chunk.length), [4, 4]);
  assert.equal(chunkItems(cool?.groups?.[0] || [])[0][0], "Seated forward fold");
  assert.equal(chunkItems(cool?.groups?.[0] || [])[1][0], "Seated calf stretch each side");
});

test("prep, core, foam, and injury lists render through the chunk helper", () => {
  for (const file of ["SessionView.tsx", "CoreDay.tsx", "FoamDay.tsx", "InjuryDay.tsx"]) {
    const source = readFileSync(new URL(`../components/${file}`, import.meta.url), "utf8");
    assert.match(source, /ChunkList/);
  }
});
