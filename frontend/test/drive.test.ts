import assert from "node:assert/strict";
import { test } from "node:test";
import { afterTool, NO_TRIP, takenBack } from "../src/moneyglobe/drive.ts";

const quote = (destination_name: string) => ({ name: "get_quote", result: { allowed: true, destination_name } });

test("the globe lets go of a country the caller took back, and draws the next trip", () => {
  const quoted = afterTool(NO_TRIP, quote("India"));
  assert.equal(quoted.to, "India");
  const dropped = takenBack(quoted);
  assert.deepEqual([dropped.to, dropped.state, dropped.count], [null, "quoted", 1]);
  const again = afterTool(dropped, quote("India"));
  assert.deepEqual([again.to, again.count], ["India", 2]);
});

test("a person still has to look at the account after a quote is taken back", () => {
  const held = afterTool(NO_TRIP, { name: "prepare_transfer", result: { allowed: false, needs_person: true } });
  assert.equal(takenBack(held).needsPerson, true);
  assert.equal(afterTool(takenBack(held), quote("Panama")).state, "held");
});
