import assert from "node:assert/strict";
import { test } from "node:test";
import { destinationFromName } from "../src/moneyglobe/destinations.ts";
import destinations from "../src/moneyglobe/destinations.json" with { type: "json" };

test("each payout destination has a distinct globe endpoint", () => {
  const targets = Object.entries(destinations);
  assert.equal(targets.length, 27);
  assert.equal(new Set(targets.map(([, target]) => target.iso)).size, targets.length);
  for (const [name, { lon, lat }] of targets) {
    assert.equal(destinationFromName(" " + name.toLowerCase()), name);
    assert.ok(Math.abs(lon) <= 180 && Math.abs(lat) <= 90);
  }
  for (const place of ["United States", "China", "North Korea", null]) {
    assert.equal(destinationFromName(place), null);
  }
});
