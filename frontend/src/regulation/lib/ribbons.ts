import * as THREE from "three";
import { numbers } from "../../numbers.ts";

/**
 * The lines on the globes - coasts, borders, the lines between states - as small files.
 *
 * A line is a ribbon with a left edge and a right one. All its numbers are whole, on a grid that cuts the globe's
 * radius in 2048. A file keeps only how far each number is from a good guess, which is seldom far, so most of them take
 * one character (numbers.ts). tools/models.ts makes the files.
 */
export const GRID = 2048;

export type Point = [number, number, number];
/** Points on the grid, three numbers each, and triangles by the places of their corners. */
export type Triangles = { at: number[]; index: number[] };

/** A mesh of ribbons that are all about as wide, and as far from the globe's middle. */
export type Part = { name: string; radius: number; width: number; ribbons: number };
/** A small mesh that is something else. */
export type Shape = { name: string; points: number; triangles: number };
export type Lines = { parts: Part[]; shapes: Shape[]; rows: string[] };

/** Asks for a number: which kind it is, and a guess of it. Kinds 0 to 7 make ribbons, and 8 to 11 the other shapes. */
export type Next = (kind: number, guess: number) => number;

/** Reads a file: a row for each kind of number, with what each guess is off by. */
export function reader(rows: string[]): Next {
  const off = rows.map(numbers);
  const at = rows.map(() => 0);
  return (kind, guess) => guess + off[kind][at[kind]++];
}

/**
 * The way across a line at its point `i` of `n`: along the ground, and square to the way the line goes there. The line
 * starts at `from`, and has a point every `step` numbers.
 */
export function across(line: number[], from: number, step: number, i: number, n: number, into: Point) {
  const o = from + i * step;
  let x = 0, y = 0, z = 0;
  // From the point before to this one, and from this one to the next, each as much. An end has only one of them.
  for (let p = i > 0 ? o - step : o; p <= o && p < from + (n - 1) * step; p += step) {
    const dx = line[p + step] - line[p];
    const dy = line[p + step + 1] - line[p + 1];
    const dz = line[p + step + 2] - line[p + 2];
    const long = Math.sqrt(dx * dx + dy * dy + dz * dz) || 1;
    x += dx / long; y += dy / long; z += dz / long;
  }
  const sx = line[o + 1] * z - line[o + 2] * y;
  const sy = line[o + 2] * x - line[o] * z;
  const sz = line[o] * y - line[o + 1] * x;
  const long = Math.sqrt(sx * sx + sy * sy + sz * sz) || 1;
  into[0] = sx / long; into[1] = sy / long; into[2] = sz / long;
}

/** Follows the ribbons of one part. The page's `next` reads a file. The tool's knows the big model, and so writes one. */
export function follow({ radius, width, ribbons }: Part, next: Next): Triangles {
  const at: number[] = [];
  const index: number[] = [];
  const far = radius * GRID;
  const p: Point = [0, 0, 0];
  const side: Point = [0, 0, 0];
  for (let r = 0; r < ribbons; r++) {
    const points = next(0, 2);
    // The axis the ribbon lies nearest to, and which end of it. Its points are on a ball, so their other two numbers all but
    // give this one.
    const near = next(1, 0);
    const up = near >> 1;
    const a = (up + 1) % 3;
    const b = (up + 2) % 3;
    const ball = (x: number, y: number) => {
      const high = Math.sqrt(Math.max(0, far * far - x * x - y * y));
      return Math.round(near & 1 ? -high : high);
    };
    const first = at.length;
    for (let i = 0; i < points; i++) {
      p[a] = next(2, p[a]);
      p[b] = next(3, p[b]);
      p[up] = next(4, ball(p[a], p[b]));
      at.push(p[0], p[1], p[2], 0, 0, 0); // The left edge, with room for the right one.
    }
    for (let i = 0; i < points; i++) {
      const o = first + i * 6;
      const q = o + 3;
      across(at, first, 6, i, points, side);
      at[q + a] = next(5, at[o + a] + Math.round(side[a] * width * GRID));
      at[q + b] = next(6, at[o + b] + Math.round(side[b] * width * GRID));
      at[q + up] = next(7, ball(at[q + a], at[q + b]));
      const n = o / 3;
      if (i) index.push(n - 2, n, n + 1, n - 2, n + 1, n - 1);
    }
  }
  return { at, index };
}

/** Follows a shape in the same way: each point is guessed to be where the last one was, and so is each corner of a triangle. */
export function trace({ points, triangles }: Shape, next: Next): Triangles {
  const at: number[] = [];
  const index: number[] = [];
  while (at.length < points * 3) at.push(next(8 + (at.length % 3), at.at(-3) ?? 0));
  while (index.length < triangles * 3) index.push(next(11, index.at(-1) ?? 0));
  return { at, index };
}

/** Lets the page draw and answer in between. Each of the steps here is short, but together they aren't on a weak phone. */
export const breath = () => new Promise<void>((done) => setTimeout(done));

/** The meshes of a file. */
export function meshesOf({ parts, shapes, rows }: Lines) {
  const next = reader(rows);
  return [...parts.map((part) => mesh(part.name, follow(part, next))), ...shapes.map((shape) => mesh(shape.name, trace(shape, next)))];
}

export function mesh(name: string, { at, index }: Triangles) {
  const shape = new THREE.BufferGeometry();
  const points = new Float32Array(at.length);
  for (let i = 0; i < at.length; i++) points[i] = at[i] / GRID;
  shape.setAttribute("position", new THREE.BufferAttribute(points, 3));
  shape.setIndex(index);
  const made = new THREE.Mesh(shape);
  made.name = name;
  return made;
}
