import assert from "node:assert/strict";
import test from "node:test";
import { isPublicPath } from "./public-routes.ts";

test("unsubscribe is a public path", () => {
  assert.equal(isPublicPath("/unsubscribe"), true);
});
