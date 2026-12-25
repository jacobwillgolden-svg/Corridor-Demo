import assert from "node:assert/strict";
import { test } from "node:test";
import { asText, numbers } from "../src/numbers.ts";
import outlines from "../src/moneyglobe/countries.json" with { type: "json" };

test("numbers come back from their text as they went in", () => {
  const all = [0, -1, 1, 30, 31, -31, -32, 960, 961, 962, -5000, 123456, -20459];
  assert.deepEqual(numbers(asText(all)), all);
  assert.equal(asText([0, -1, 1, -2]), "#$%&");
  assert.match(asText(all), /^[#-~]+$/);
});

test("each outline goes round the place its country is marked at", () => {
  for (const [iso, { at, unit, from, polys }] of Object.entries(outlines.countries)) {
    let [x, y] = from;
    const [lons, lats]: number[][] = [[], []];
    for (const ring of polys.flat().map(numbers)) {
      for (let i = 0; i < ring.length; i += 2) {
        lons.push(((x += ring[i]) * unit) / 1000);
        lats.push(((y += ring[i + 1]) * unit) / 1000);
      }
    }
    for (const [middle, all] of [[at[0], lons], [at[1], lats]] as [number, number[]][]) {
      assert.ok(Math.min(...all) < middle && middle < Math.max(...all), `${iso} is somewhere else`);
    }
  }
});
