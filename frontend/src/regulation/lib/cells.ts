import * as THREE from "three";
import cells from "../models/cells.json" with { type: "json" };
import { breath } from "../../breath.ts";
import { across, GRID, mesh, type Point } from "./ribbons.ts";

/**
 * What is a pattern on the globes: hexagons, tiles, circles. A file only has to say which cell belongs to what, one
 * character for each (models/cells.json, from tools/models.ts). Where a cell lies is worked out here.
 */
const LONG = 0.85065080835204;
const SHORT = 0.5257311121191336;
/** An icosahedron: its corners, a to l, and its faces by them. The cells come in this order, and a cell's place in it sets how it flickers. */
export const LYING: Point[] = [
  [0, -LONG, SHORT], [-LONG, -SHORT, 0], [-SHORT, 0, LONG], [SHORT, 0, LONG], [0, -LONG, -SHORT], [LONG, -SHORT, 0],
  [-LONG, SHORT, 0], [0, LONG, SHORT], [-SHORT, 0, -LONG], [LONG, SHORT, 0], [0, LONG, -SHORT], [SHORT, 0, -LONG],
];
const FACES = "abc adc aeb aef adf cgb cdh cgh bei bgi hjd hkg hjk ile ikg ilk fle fjd fjl kjl".split(" ");
/** The same, standing on a corner, in the round numbers Blender has for it. */
export const UPRIGHT: Point[] = [
  [0, -200, 0], [-55.277, -89.443, 170.128], [144.72, -89.443, 105.144], [144.72, -89.443, -105.144], [-178.885, -89.443, 0], [-55.277, -89.443, -170.128],
  [55.277, 89.443, 170.128], [178.885, 89.443, 0], [-144.72, 89.443, 105.144], [55.277, 89.443, -170.128], [0, 200, 0], [-144.72, 89.443, -105.144],
];

/** Puts a point on the ball: the same way from the middle, and 1 away. */
function put(into: Float64Array, o: number, x: number, y: number, z: number) {
  const long = Math.sqrt(x * x + y * y + z * z);
  into[o] = x / long;
  into[o + 1] = y / long;
  into[o + 2] = z / long;
}

/**
 * A ball of small triangles: each face of the icosahedron cut in `cut` rows. `at` has the points, face by face and row by
 * row. Round each is a hexagon, whose corners are the middles of the triangles that meet there: `middles` has room for six
 * to a point, and `many` says how many there are. A point on the edge of a face comes with every face it is on, each time
 * with that face's triangles only.
 */
export function ball(cut: number, corners: Point[]) {
  const each = ((cut + 1) * (cut + 2)) / 2;
  const count = FACES.length * each;
  const at = new Float64Array(count * 3);
  const middles = new Float64Array(count * 18);
  const many = new Uint8Array(count);
  FACES.forEach((face, f) => {
    const [a, b, c] = [...face].map((letter) => corners[letter.charCodeAt(0) - 97]);
    const place = (i: number, j: number) => f * each + i * (cut + 1) - (i * (i - 1)) / 2 + j;
    const triangle = (p: number, q: number, r: number) => {
      const x = at[p * 3] + at[q * 3] + at[r * 3];
      const y = at[p * 3 + 1] + at[q * 3 + 1] + at[r * 3 + 1];
      const z = at[p * 3 + 2] + at[q * 3 + 2] + at[r * 3 + 2];
      put(middles, p * 18 + 3 * many[p]++, x, y, z);
      put(middles, q * 18 + 3 * many[q]++, x, y, z);
      put(middles, r * 18 + 3 * many[r]++, x, y, z);
    };
    for (let i = 0; i <= cut; i++) {
      for (let j = 0; j <= cut - i; j++) {
        const k = cut - i - j;
        put(at, place(i, j) * 3, a[0] * k + b[0] * j + c[0] * i, a[1] * k + b[1] * j + c[1] * i, a[2] * k + b[2] * j + c[2] * i);
      }
    }
    for (let i = 0; i < cut; i++) {
      for (let j = 0; j < cut - i; j++) {
        triangle(place(i, j), place(i, j + 1), place(i + 1, j));
        if (i + j < cut - 1) triangle(place(i, j + 1), place(i + 1, j + 1), place(i + 1, j));
      }
    }
  });
  return { count, at, middles, many };
}

/** The cells the sharp globe comes up in, eight numbers each: the middle, the way a corner points, the size, and the region or -1 for the sea. */
export async function hexCells() {
  await breath();
  const { regions, radius, cut, map } = cells.fine;
  const { count, at, middles, many } = ball(cut, LYING);
  const data = new Float64Array(count * 8);
  const round = (value: number, by: number) => Math.round(value * by) / by; // As they always were.
  let n = 0;
  for (let i = 0; i < count; i++) {
    if (map[i] === " ") continue; // It came with an earlier face.
    const x = at[i * 3];
    const y = at[i * 3 + 1];
    const z = at[i * 3 + 2];
    const o = i * 18;
    let reach = 0;
    for (let m = o; m < o + many[i] * 3; m += 3) {
      const dx = middles[m] - x;
      const dy = middles[m + 1] - y;
      const dz = middles[m + 2] - z;
      reach += Math.sqrt(dx * dx + dy * dy + dz * dz) / many[i];
    }
    const along = middles[o] * x + middles[o + 1] * y + middles[o + 2] * z;
    const wx = middles[o] - x * along;
    const wy = middles[o + 1] - y * along;
    const wz = middles[o + 2] - z * along;
    const long = Math.sqrt(wx * wx + wy * wy + wz * wz);
    data[n] = round(x, 1e4);
    data[n + 1] = round(y, 1e4);
    data[n + 2] = round(z, 1e4);
    data[n + 3] = round(wx / long, 1e3);
    data[n + 4] = round(wy / long, 1e3);
    data[n + 5] = round(wz / long, 1e3);
    data[n + 6] = round(reach * Math.sqrt(3) * radius, 1e4);
    data[n + 7] = map[i] === "." ? -1 : Number(map[i]);
    n += 8;
  }
  return { regions, radius, stride: 8, count: n / 8, data };
}

const partsOf = (names: Record<string, string>) =>
  new Map(Object.entries(names).map(([letter, name]) => [letter, { name, at: [] as number[], index: [] as number[] }]));

/** The globe of plates: raised hexagons for the land, a mesh for each region, and flat ones for the sea, round a dark ball. */
export async function crust() {
  const model = new THREE.Group();
  for (const { cut, map, share, radius, thick, names } of [cells.land, cells.sea]) {
    await breath();
    const { count, at: points, middles, many } = ball(cut, UPRIGHT);
    const plates = new Map<number, { letter: string; corners: number[] }>(); // The corners by where they are in `middles`.
    for (let i = 0; i < count; i++) {
      if (map[i] === ".") continue;
      let place = 0;
      for (let k = 0; k < 3; k++) place = place * 1e5 + Math.round((points[i * 3 + k] + 1) * 1e4);
      let plate = plates.get(place);
      if (!plate) plates.set(place, (plate = { letter: map[i], corners: [] }));
      for (let k = 0; k < many[i]; k++) plate.corners.push(i * 18 + k * 3); // If it lies across two faces, the rest come with the next one.
    }
    await breath();
    const parts = partsOf(names);
    const turn = new Float64Array(middles.length);
    const inTurn = (p: number, q: number) => turn[p] - turn[q];
    for (const { letter, corners } of plates.values()) {
      const { at, index } = parts.get(letter)!;
      const m = corners.length;
      let x = 0, y = 0, z = 0; // The middle of the plate, on the ball. Its corners are drawn towards it, to leave a gap.
      for (const o of corners) {
        x += middles[o];
        y += middles[o + 1];
        z += middles[o + 2];
      }
      const long = Math.sqrt(x * x + y * y + z * z);
      x /= long; y /= long; z /= long;
      // The corners come in turn, round the middle from the first one.
      const a = middles[corners[0]], b = middles[corners[0] + 1], c = middles[corners[0] + 2];
      const sx = y * c - z * b, sy = z * a - x * c, sz = x * b - y * a;
      const fx = sy * z - sz * y, fy = sz * x - sx * z, fz = sx * y - sy * x;
      for (const o of corners) {
        turn[o] = Math.atan2(middles[o] * sx + middles[o + 1] * sy + middles[o + 2] * sz, middles[o] * fx + middles[o + 1] * fy + middles[o + 2] * fz);
      }
      corners.sort(inTurn);
      const n = at.length / 3;
      for (const lift of thick ? [-thick / 2, thick / 2] : [0]) {
        for (const o of corners) {
          const px = x + (middles[o] - x) * share;
          const py = y + (middles[o + 1] - y) * share;
          const pz = z + (middles[o + 2] - z) * share;
          const by = radius / Math.sqrt(px * px + py * py + pz * pz);
          at.push((px * by + x * lift) * GRID, (py * by + y * lift) * GRID, (pz * by + z * lift) * GRID);
        }
      }
      for (let k = 0; k < m; k++) {
        const next = (k + 1) % m;
        if (!thick) {
          if (k && next) index.push(n, n + k, n + next); // The sea is flat.
          continue;
        }
        if (k && next) index.push(n, n + next, n + k, n + m, n + m + k, n + m + next); // The land has a floor, a top and sides.
        index.push(n + k, n + next, n + m + k, n + next, n + m + next, n + m + k);
      }
    }
    for (const part of parts.values()) model.add(mesh(part.name, part));
  }
  await breath();
  const standing = Math.PI / 2 + Math.atan2(SHORT, LONG);
  const core = new THREE.Mesh(new THREE.IcosahedronGeometry(0.985, 7).rotateX(standing).rotateY(Math.PI / 2));
  core.name = "Globe_Core";
  return model.add(core);
}

/** A point on the grid the lines are stored on, so that the picture is what it always was. The grid is coarser past 1. */
function snap(into: number[], x: number, y: number, z: number) {
  const step = Math.max(Math.abs(x), Math.abs(y), Math.abs(z)) * GRID < GRID - 0.5 ? 1 : 2;
  into.push(Math.round((x * GRID) / step) * step, Math.round((y * GRID) / step) * step, Math.round((z * GRID) / step) * step);
}

const RAD = Math.PI / 180;

/** The land's surface, a mesh for each region: rows of tiles between circles of latitude, about as wide as they are high. */
export function landTiles() {
  const { high, south, radius, rows, names } = cells.tiles;
  const parts = partsOf(names);
  rows.forEach((row, r) => {
    const low = (south + r * high) * RAD;
    const top = (south + (r + 1) * high) * RAD;
    const corner = (into: number[], k: number, lat: number) => {
      const lon = ((360 * k) / row.length - 180) * RAD;
      snap(into, radius * Math.cos(lat) * Math.cos(lon), radius * Math.sin(lat), -radius * Math.cos(lat) * Math.sin(lon));
    };
    for (let i = 0; i < row.length; i++) {
      if (row[i] === ".") continue;
      const { at, index } = parts.get(row[i])!;
      const n = at.length / 3;
      corner(at, i, low);
      corner(at, i + 1, low);
      corner(at, i + 1, top);
      corner(at, i, top);
      index.push(n, n + 1, n + 2, n, n + 2, n + 3);
    }
  });
  return Array.from(parts.values(), (part) => mesh(part.name, part));
}

/** Circles of latitude and longitude, fifteen degrees apart. The equator is twice as wide. */
export function graticule() {
  const at: number[] = [];
  const index: number[] = [];
  const side: Point = [0, 0, 0];
  const line = (points: number, width: number, lonAt: (i: number) => number, latAt: (i: number) => number) => {
    const middle: number[] = [];
    for (let i = 0; i < points; i++) {
      const lon = lonAt(i) * RAD;
      const lat = latAt(i) * RAD;
      middle.push(1.008 * Math.cos(lat) * Math.cos(lon), 1.008 * Math.sin(lat), -1.008 * Math.cos(lat) * Math.sin(lon));
    }
    for (let i = 0; i < points; i++) {
      const o = i * 3;
      const n = at.length / 3;
      across(middle, 0, 3, i, points, side);
      snap(at, middle[o] - (side[0] * width) / 2, middle[o + 1] - (side[1] * width) / 2, middle[o + 2] - (side[2] * width) / 2);
      snap(at, middle[o] + (side[0] * width) / 2, middle[o + 1] + (side[1] * width) / 2, middle[o + 2] + (side[2] * width) / 2);
      if (i) index.push(n - 2, n, n + 1, n - 2, n + 1, n - 1);
    }
  };
  for (let lat = -75; lat <= 75; lat += 15) line(181, lat ? 0.004927 : 0.0096, (i) => 2 * i - 180, () => lat);
  for (let lon = -180; lon < 180; lon += 15) line(79, 0.004927, () => lon, (i) => 2 * i - 78);
  return mesh("sharp_grid", { at, index });
}
