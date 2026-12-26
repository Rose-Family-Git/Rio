import assert from "node:assert/strict";
import test from "node:test";
import { ApiError, termsRequired } from "./api.ts";
import { warmDestinationReads } from "./enter.ts";

test("termsRequired is true only for 403 terms_required", () => {
  assert.equal(termsRequired(new ApiError(403, "Please agree.", "terms_required")), true);
  assert.equal(termsRequired(new ApiError(403, "no", "other")), false);
  assert.equal(termsRequired(new ApiError(401, "Sign in again.")), false);
  assert.equal(termsRequired(new Error("no")), false);
});

test("warmDestinationReads skips heart-rate and season when Terms are open", async () => {
  const calls: string[] = [];
  const previous = globalThis.fetch;
  globalThis.fetch = (async (url) => {
    calls.push(String(url));
    return new Response(JSON.stringify({}), { status: 200 });
  }) as typeof fetch;
  try {
    warmDestinationReads({ legal_accepted: false });
    await new Promise((resolve) => setTimeout(resolve, 20));
    assert.equal(calls.some((path) => path.includes("/heart-rate") || path.includes("/seasons/current")), false);
    warmDestinationReads({ legal_accepted: true });
    await new Promise((resolve) => setTimeout(resolve, 20));
    assert.equal(calls.some((path) => path.includes("/heart-rate")), true);
    assert.equal(calls.some((path) => path.includes("/seasons/current")), true);
  } finally {
    globalThis.fetch = previous;
  }
});
