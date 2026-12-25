import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { paperBlock } from "../src/cube/shape.ts";
import { REGION_IDS, regionFromMesh } from "../src/regulation/data/regulators.ts";
import { crust, graticule, hexCells, landTiles } from "../src/regulation/lib/cells.ts";
import { meshesOf } from "../src/regulation/lib/ribbons.ts";
import { asText, numbers } from "../src/numbers.ts";
import outlines from "../src/moneyglobe/countries.json" with { type: "json" };

test("numbers come back from their text as they went in", () => {
  const all = [0, -1, 1, 30, 31, -31, -32, 960, 961, 962, -5000, 123456, -20459];
  assert.deepEqual(numbers(asText(all)), all);
  assert.equal(asText([0, -1, 1, -2]), "#$%&");
  assert.match(asText(all), /^[#-~]+$/);
});

const read = (name: string) => meshesOf(JSON.parse(readFileSync(new URL(`../src/regulation/models/${name}.json`, import.meta.url), "utf8")));

test("the sharp globe still has every triangle of the big model it was made from", () => {
  const triangles: string[] = [];
  for (const { name, geometry } of [...read("lines"), ...read("states"), ...landTiles(), graticule()]) {
    const { array } = geometry.attributes.position;
    const index = geometry.index!.array;
    for (let i = 0; i < index.length; i += 3) {
      const corners = [0, 1, 2].map((k) => array.slice(index[i + k] * 3, index[i + k] * 3 + 3).join());
      triangles.push(`${name} ${[0, 1, 2].map((k) => [corners[k], corners[(k + 1) % 3], corners[(k + 2) % 3]].join(" ")).sort()[0]}`);
    }
  }
  assert.equal(triangles.length, 59138);
  // Of holo_sharp_globe.glb, as it was in the first commit.
  assert.equal(createHash("sha256").update(triangles.sort().join("\n")).digest("hex").slice(0, 16), "9ae000a9cf17d518");
});

test("every part of the world has hexagons, tiles, a coast and plates to click", async () => {
  const { regions, stride, count, data } = await hexCells();
  assert.equal(count, 12995);
  const lit = new Set(Array.from({ length: count }, (_, i) => regions[data[i * stride + 7]]));
  const plates = (await crust()).children.map(({ name }) => name);
  const sharp = [...read("lines"), ...landTiles()].map(({ name }) => name);
  for (const region of REGION_IDS) {
    assert.ok(lit.has(region), `${region} has no hexagons`);
    assert.equal(plates.filter((name) => regionFromMesh(name) === region).length, region === "Asia" ? 2 : 1); // The Middle East is Asia's.
    for (const kind of ["coast", "fill"]) assert.ok(sharp.includes(`sharp_${kind}_${region}`), `${region} has no ${kind}`);
  }
  assert.ok(plates.includes("Globe_Ocean") && plates.includes("Globe_Core"));
});

test("a plate lies where its country is", async () => {
  const israel = (await crust()).getObjectByName("Globe_Israel") as ReturnType<typeof graticule>;
  israel.geometry.computeBoundingSphere();
  const { x, y, z } = israel.geometry.boundingSphere!.center.normalize();
  const [lon, lat] = [Math.atan2(-z, x), Math.asin(y)].map((angle) => Math.round((angle * 180) / Math.PI));
  assert.deepEqual([lon, lat], [35, 31]);
});

test("the paper block is a box of one, a little worn at its edges", () => {
  const { position, normal } = paperBlock().attributes;
  const far = Array.from(position.array, Math.abs);
  assert.equal(position.count, 6 * 17 * 17);
  assert.equal(Math.max(...far), 0.5);
  for (let i = 0; i < position.count; i++) {
    const [out, , flat] = far.slice(i * 3, i * 3 + 3).sort((a, b) => b - a);
    assert.ok(out > 0.48, "a dent goes too deep");
    if (flat < 0.478 && out === 0.5) assert.ok(Math.max(...Array.from(normal.array.slice(i * 3, i * 3 + 3), Math.abs)) > 0.9, "a side isn't flat");
  }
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
