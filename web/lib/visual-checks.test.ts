import assert from "node:assert/strict";
import test from "node:test";
import { checkStorageKey } from "./visual-checks.ts";

test("visual checks use a per-date localStorage key", () => {
  assert.equal(checkStorageKey("session", "2026-12-20"), "rio-session-checks:2026-12-20");
  assert.equal(checkStorageKey("stretch", "2026-11-10"), "rio-stretch-checks:2026-11-10");
  assert.equal(checkStorageKey("core", "2026-11-10"), "rio-core-checks:2026-11-10");
  assert.equal(checkStorageKey("foam", "2026-11-10"), "rio-foam-checks:2026-11-10");
});
