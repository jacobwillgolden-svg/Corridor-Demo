/**
 * Makes the small files that the globes and the paper block are drawn from, out of the big models Blender made:
 *
 *     node tools/models.ts
 *
 * It needs the frontend's packages (npm ci), and the git history: the big models aren't in the tree any more, so they are
 * read from the commit they came with. At the end the small files are read back as the page reads them, and what comes out
 * is compared with the big models.
 */
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { brotliCompressSync } from "node:zlib";
import { MeshoptDecoder } from "../frontend/node_modules/three/examples/jsm/libs/meshopt_decoder.module.js";
import { paperBlock, shapeBlock } from "../frontend/src/cube/shape.ts";
import { asText } from "../frontend/src/numbers.ts";
import { ball, crust, graticule, hexCells, landTiles, LYING, UPRIGHT } from "../frontend/src/regulation/lib/cells.ts";
import { follow, GRID, meshesOf, trace, type Next, type Part, type Point } from "../frontend/src/regulation/lib/ribbons.ts";

const ROOT = join(import.meta.dirname, "..");
const GLOBES = "frontend/src/regulation/models";
const COMMIT = "5a8abfc";
const REGIONS = ["Africa", "Asia", "Europe", "Israel", "MiddleEast", "NorthAmerica", "Oceania", "SouthAmerica"];

type Triangles = { at: Point[]; index: number[]; page?: ArrayLike<number> };
type Ribbon = { left: Point[]; right: Point[] };

const big = (path: string) => execFileSync("git", ["show", `${COMMIT}:${path}`], { cwd: ROOT, maxBuffer: 1 << 24 });

/** The meshes of a GLB by name: their points and triangles, and where on its pages a point of the block lies. */
async function meshes(file: Buffer): Promise<Map<string, Triangles>> {
  const length = file.readUInt32LE(12);
  const gltf = JSON.parse(file.toString("utf8", 20, 20 + length));
  const data = file.subarray(28 + length);
  await MeshoptDecoder.ready;
  const read = (accessor: number) => {
    const { bufferView, count, componentType, type } = gltf.accessors[accessor];
    const { byteOffset = 0, byteLength, extensions } = gltf.bufferViews[bufferView];
    const packed = extensions?.EXT_meshopt_compression;
    let bytes = Uint8Array.from(data.subarray(byteOffset, byteOffset + byteLength));
    if (packed) {
      const source = Uint8Array.from(data.subarray(packed.byteOffset, packed.byteOffset + packed.byteLength));
      bytes = new Uint8Array(packed.count * packed.byteStride);
      MeshoptDecoder.decodeGltfBuffer(bytes, packed.count, packed.byteStride, source, packed.mode, packed.filter);
    }
    return componentType === 5126 ? new Float32Array(bytes.buffer, 0, count * Number(type.slice(3))) : new Uint16Array(bytes.buffer, 0, count);
  };
  const found = new Map<string, Triangles>();
  for (const { name, mesh } of gltf.nodes) {
    if (mesh === undefined) continue;
    const { attributes, indices } = gltf.meshes[mesh].primitives[0];
    const flat = read(attributes.POSITION);
    const at = Array.from({ length: flat.length / 3 }, (_, i) => [flat[i * 3], flat[i * 3 + 1], flat[i * 3 + 2]] as Point);
    found.set(name, { at, index: [...read(indices)], page: "TEXCOORD_0" in attributes ? read(attributes.TEXCOORD_0) : undefined });
  }
  return found;
}

const middleOf = (points: Point[]) => {
  const sum = points.reduce((all, p) => [all[0] + p[0], all[1] + p[1], all[2] + p[2]]);
  return sum.map((one) => one / Math.hypot(...sum)) as Point;
};
const apart = (a: number[], b: number[]) => Math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2);
const pointsOf = (cut: number, corners: Point[]) => {
  const { count, at } = ball(cut, corners);
  return Array.from({ length: count }, (_, i) => [...at.subarray(i * 3, i * 3 + 3)]);
};

/** Which region each small hexagon belongs to: "." for the sea, " " for a point an earlier face has already. */
function fine({ data, count }: { data: number[]; count: number }) {
  let map = "";
  let next = 0;
  for (const at of pointsOf(36, LYING)) {
    const cell = data.slice(next * 8, next * 8 + 8);
    const here = next < count && apart(cell, at) < 5e-4;
    map += !here ? " " : cell[7] < 0 ? "." : cell[7];
    if (here) next++;
  }
  if (next < count) throw new Error(`${count - next} hexagons have no place.`);
  return { regions: REGIONS, radius: 1.022, cut: 36, map };
}

/** The mesh of the plate at each point of a ball: "." for no plate, " " for one an earlier face has already. */
function plates(crust: Map<string, Triangles>, cut: number, names: Record<string, string>) {
  const all: { letter: string; middle: Point; used?: boolean }[] = [];
  for (const [letter, name] of Object.entries(names)) {
    const { at, index } = crust.get(name)!;
    const first = at.map((_, i) => i); // A plate is what hangs together. Each of its points leads to its first one.
    const lead = (i: number): number => (first[i] === i ? i : (first[i] = lead(first[i])));
    index.forEach((i, k) => (first[lead(i)] = lead(index[k - (k % 3)])));
    for (const points of Map.groupBy(at.keys(), lead).values()) all.push({ letter, middle: middleOf(points.map((i) => at[i])) });
  }
  let map = "";
  for (const at of pointsOf(cut, UPRIGHT)) {
    const plate = all.find(({ middle }) => apart(middle, at) < 0.2 / cut);
    map += !plate ? "." : plate.used ? " " : plate.letter;
    if (plate) plate.used = true;
  }
  if (all.some(({ used }) => !used)) throw new Error("Some plates have no place.");
  return { cut, map, names };
}

/** The land's tiles, a letter each, in rows from the south and from the west. */
function tiles(sharp: Map<string, Triangles>, names: Record<string, string>) {
  const high = 1.5;
  const rows = new Map<number, string[]>();
  for (const [letter, name] of Object.entries(names)) {
    const { at, index } = sharp.get(name)!;
    for (let i = 0; i < index.length; i += 6) {
      const [x, y, z] = middleOf([0, 1, 2, 5].map((k) => at[index[i + k]]));
      const r = Math.floor((Math.asin(y) * 180) / Math.PI / high);
      if (!rows.has(r)) rows.set(r, Array(Math.round((360 / high) * Math.cos(((r + 0.5) * high * Math.PI) / 180))).fill("."));
      const row = rows.get(r)!;
      row[Math.floor(((Math.atan2(-z, x) / Math.PI + 1) / 2) * row.length)] = letter;
    }
  }
  const from = Math.min(...rows.keys());
  return { high, south: from * high, radius: 1.02, names, rows: Array.from(rows.keys(), (_, i) => rows.get(from + i)!.join("")) };
}

/** The ribbons of a mesh, joined from its pairs of triangles, and as long as they get. */
function ribbons({ at, index }: Triangles): Ribbon[] {
  const same = (a: Point, b: Point) => a.join() === b.join();
  const whole = at.map((p) => p.map((one) => one * GRID) as Point);
  const pairs = Array.from({ length: index.length / 6 }, (_, i) => {
    const corners = index.slice(i * 6, i * 6 + 6).map((one) => whole[one]);
    for (let turn = 0; turn < 9; turn++) {
      const [l0, l1, r1] = [0, 1, 2].map((k) => corners[(k + turn) % 3]);
      const [m0, m1, r0] = [0, 1, 2].map((k) => corners[3 + ((k + Math.floor(turn / 3)) % 3)]);
      if (same(l0, m0) && same(r1, m1)) return [l0, r0, l1, r1];
    }
    throw new Error("These two triangles are no part of a ribbon.");
  });
  const starts = new Map<string, { pair: number; left: Point; right: Point }[]>();
  const start = (left: Point, right: Point, to: { pair: number; left: Point; right: Point }) => {
    const key = `${left} ${right}`;
    if (!starts.get(key)?.push(to)) starts.set(key, [to]);
  };
  pairs.forEach(([l0, r0, l1, r1], pair) => {
    start(l0, r0, { pair, left: l1, right: r1 });
    start(r1, l1, { pair, left: r0, right: l0 }); // The same two triangles, walked the other way.
  });
  const used = new Set<number>();
  const grow = ({ left, right }: Ribbon) => {
    for (;;) {
      const next = starts.get(`${left.at(-1)} ${right.at(-1)}`)?.find(({ pair }) => !used.has(pair));
      if (!next) return;
      used.add(next.pair);
      left.push(next.left);
      right.push(next.right);
    }
  };
  return pairs.flatMap(([l0, r0, l1, r1], pair) => {
    if (used.has(pair)) return [];
    used.add(pair);
    const one = { left: [l0, l1], right: [r0, r1] };
    grow(one);
    const back = { left: one.right.reverse(), right: one.left.reverse() };
    grow(back);
    return [back];
  });
}

/** The file for some meshes. The page's own code follows them here too, and what its guesses are off by is kept. */
function lines(sharp: Map<string, Triangles>, ribboned: Omit<Part, "ribbons">[], others: string[]) {
  const rows: number[][] = Array.from({ length: 12 }, () => []);
  const teller = (values: number[]): Next => {
    let i = 0;
    return (kind, guess) => {
      rows[kind].push(values[i] - guess);
      return values[i++];
    };
  };
  const parts = ribboned.map((part) => {
    const all = ribbons(sharp.get(part.name)!);
    const values = all.flatMap(({ left, right }) => {
      const near = [0, 1, 2].reduce((most, k) => (Math.abs(left[0][k]) > Math.abs(left[0][most]) ? k : most), 0);
      const numbers = [...left, ...right].flatMap((p) => [p[(near + 1) % 3], p[(near + 2) % 3], p[near]]);
      return [left.length, near * 2 + (left[0][near] < 0 ? 1 : 0), ...numbers];
    });
    const whole = { ...part, ribbons: all.length };
    follow(whole, teller(values));
    return whole;
  });
  const shapes = others.map((name) => {
    const { at, index } = sharp.get(name)!;
    const places = [...new Set(index.map((one) => at[one].join()))]; // Each point once, in the order the triangles come to it.
    const corners = index.map((one) => places.indexOf(at[one].join()));
    const shape = { name, points: places.length, triangles: corners.length / 3 };
    trace(shape, teller([...places.flatMap((place) => place.split(",").map((one) => Number(one) * GRID)), ...corners]));
    return shape;
  });
  return { parts, shapes, rows: rows.map(asText) };
}

/** How far in each point of the paper block is worn. The page's own code shapes a block that isn't, and one that is worn evenly. */
function wear({ at, page }: Triangles) {
  const step = 0.00002;
  const name = (x: number, y: number) => `${x.toFixed(4)} ${y.toFixed(4)}`;
  const old = new Map(at.map((p, i) => [name(page![i * 2], page![i * 2 + 1]), p]));
  const [whole, even] = [0, 1].map((one) => shapeBlock(0.001, at.map(() => one)).attributes);
  const worn = new Map<string, number>();
  for (let i = 0; i < whole.position.count; i++) {
    const p = [0, 1, 2].map((k) => whole.position.array[i * 3 + k]);
    const inward = p.map((one, k) => (even.position.array[i * 3 + k] - one) / 0.001);
    const real = old.get(name(whole.uv.getX(i), whole.uv.getY(i)))!;
    worn.set(p.join(), p.reduce((sum, one, k) => sum + (real[k] - one) * inward[k], 0));
  }
  return { step, worn: Array.from(worn.values(), (one) => Math.round(one / step)) };
}

function save(path: string, content: object) {
  const text = JSON.stringify(content);
  writeFileSync(join(ROOT, path), text);
  console.log(`${path}: ${Buffer.byteLength(text)} bytes, ${brotliCompressSync(text).length} on the way to a visitor`);
}

const plated = await meshes(big(`${GLOBES}/globe.glb`));
const sharp = await meshes(big(`${GLOBES}/holo_sharp_globe.glb`));
const hexagons = JSON.parse(big(`${GLOBES}/holo_hexglobe.json`).toString()) as { data: number[]; count: number };
const block = (await meshes(big("frontend/src/cube/block.glb"))).get("Block")!;

function make() {
  const named = (before: string, regions = REGIONS) => Object.fromEntries(regions.map((name) => [REGIONS.indexOf(name), before + name]));
  save(`${GLOBES}/cells.json`, {
    fine: fine(hexagons),
    land: { ...plates(plated, 32, named("Globe_")), share: 0.84, radius: 1.012, thick: 0.01 },
    sea: { ...plates(plated, 16, { "~": "Globe_Ocean" }), share: 0.86, radius: 1, thick: 0 },
    tiles: tiles(sharp, named("sharp_fill_", REGIONS.filter((name) => name !== "Israel"))),
  });
  const coast = (name: string) => (name === "Israel" ? { radius: 1.027, width: 0.0033 } : { radius: 1.026, width: 0.0072 });
  save(`${GLOBES}/lines.json`, lines(sharp, [
    { name: "sharp_border", radius: 1.026, width: 0.004 },
    ...REGIONS.map((name) => ({ name: `sharp_coast_${name}`, ...coast(name) })),
  ], ["sharp_fill_Israel"]));
  save(`${GLOBES}/states.json`, lines(sharp, [{ name: "sharp_states", radius: 1.025, width: 0.0028 }], ["sharp_isr_fill", "sharp_isr_outline"]));
  save("frontend/src/cube/block.json", wear(block));
}

/** Everything the page works out from the small files, against the big models. */
async function check() {
  const say = (what: string, off: number, most: number) => {
    console.log(`${what}: ${off ? `off by ${off.toExponential(1)} at most` : "the same to the last bit"}`);
    if (off > most) throw new Error(`${what} came out wrong.`);
  };
  const pointsIn = (at: ArrayLike<number>) => Array.from({ length: at.length / 3 }, (_, i) => [at[i * 3], at[i * 3 + 1], at[i * 3 + 2]]);
  /** The triangles by their corners' places, each from the same corner on, so that their order doesn't matter. */
  const triangles = (at: number[][], index: ArrayLike<number>) => Array.from({ length: index.length / 3 }, (_, i) => {
    const corners = [0, 1, 2].map((k) => at[index[i * 3 + k]].join());
    return [0, 1, 2].map((k) => [corners[k], corners[(k + 1) % 3], corners[(k + 2) % 3]].join(" ")).sort()[0];
  }).sort().join("\n");
  const read = (name: string) => meshesOf(JSON.parse(readFileSync(join(ROOT, GLOBES, name), "utf8")));
  const made = new Map([...read("lines.json"), ...read("states.json"), ...landTiles(), graticule()].map((one) => [one.name, one.geometry]));
  const other = [...sharp].filter(([name, { at, index }]) =>
    triangles(at, index) !== triangles(pointsIn(made.get(name)!.attributes.position.array), made.get(name)!.index!.array));
  say(`The sharp globe's ${sharp.size} meshes`, other.length || made.size - sharp.size, 0);

  const { data, count } = await hexCells();
  say(`${count} hexagons`, count === hexagons.count ? Math.max(...hexagons.data.map((one, i) => Math.abs(one - data[i]))) : 1, 0.0011);

  let off = 0;
  for (const { name, geometry } of (await crust()).children as { name: string; geometry: ReturnType<typeof paperBlock> }[]) {
    if (name === "Globe_Core") continue; // A plain ball.
    const { at, index } = plated.get(name)!;
    const now = pointsIn(geometry.attributes.position.array);
    if (now.length !== at.length || geometry.index!.count !== index.length) throw new Error(`${name} has lost some plates.`);
    for (const p of now) off = Math.max(off, at.reduce((least, q) => Math.min(least, apart(p, q)), 1));
  }
  say("The crust's plates", off, 1e-5);

  const { position, uv } = paperBlock().attributes;
  const spot = (x: number, y: number) => `${x.toFixed(4)} ${y.toFixed(4)}`;
  const old = new Map(block.at.map((p, i) => [spot(block.page![i * 2], block.page![i * 2 + 1]), p]));
  say("The paper block", Math.max(...pointsIn(position.array).map((p, i) => apart(p, old.get(spot(uv.getX(i), uv.getY(i))) ?? [9, 9, 9]))), 2e-5);
}

if (process.argv[2] === "check") await check();
else {
  make();
  execFileSync(process.execPath, [import.meta.filename, "check"], { stdio: "inherit" }); // By itself, as the page's code reads its files when it starts.
}
