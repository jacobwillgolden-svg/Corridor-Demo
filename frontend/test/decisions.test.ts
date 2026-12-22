import assert from "node:assert/strict";
import { test } from "node:test";
import { balancesFromTool, decisionFromTool, isStranger } from "../src/decisions.ts";

test("nothing of an account is on the page while he doesn't know who is calling", () => {
  for (const stage of ["greeting", "verification"]) assert.equal(isStranger(stage), true, stage);
  for (const stage of ["verified", "quoting", "readback", "awaiting_yes", "confirmed", "refused", "status", "handed_off"]) {
    assert.equal(isStranger(stage), false, stage);
  }
});

test("a request before the ID shows no balance, and why he doesn't quote it yet", () => {
  const event = {
    type: "tool", name: "get_quote", reason: "First he asks who is calling. What they asked for is kept.",
    result: { allowed: false, needs_person: false },
  };
  assert.equal(balancesFromTool(event), null);
  assert.deepEqual(decisionFromTool(event), {
    asked: "Look up a quote", decided: "refused", why: "First he asks who is calling. What they asked for is kept.", moved: false,
  });
});
