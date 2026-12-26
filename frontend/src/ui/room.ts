/** How good the visitor's connection is, and when there is room on it for what a call doesn't need.
 *
 * Safari on a phone tells a page nothing about its connection, so this goes by how long the page's own files took. */

import { breath } from "../breath.ts";

export type Line = "good" | "weak" | "poor";

/** What the browser says, where it says anything. */
type Told = { saveData?: boolean; effectiveType?: string };

const FAR_MS = 180; // There and back. A phone with a good 4G signal needs about 50.
const TOO_FAR_MS = 450;
const FAST = 250; // Kilobytes a second. With that, a server on another continent isn't far.
const SLOW = 120;
const TOO_SLOW = 35;
const ENOUGH = 40; // Kilobytes, to tell how fast they come.
const THIN = 60; // Slower than that, also with less of them, and his voice in full size wouldn't fit.

let trip = Infinity;
let guess = 0; // The trip, while it isn't known.
let speed = Infinity;
let soFar = Infinity; // The speed, also of the first few kilobytes.

/** Whether it came over the network. Of a file from its cache a browser says that 0 bytes came, and Safari that 300 did, at no time at all. */
const came = ({ transferSize, encodedBodySize, requestStart, responseStart }: PerformanceResourceTiming) =>
  responseStart > requestStart && transferSize > encodedBodySize && (encodedBodySize > 300 || transferSize >= encodedBodySize + 300);

function look() {
  const [page] = performance.getEntriesByType("navigation") as PerformanceNavigationTiming[];
  const files = (performance.getEntriesByType("resource") as PerformanceResourceTiming[]).filter((file) => came(file) && file.responseEnd > 0);
  const near = (ms: number) => (trip = Math.min(trip, ms));
  let size = 0, took = 0, until = 0;
  for (const file of [...files, ...(page ? [page] : [])].sort((a, b) => a.responseStart - b.responseStart)) {
    if (file.connectEnd > file.connectStart) near((file.secureConnectionStart || file.connectEnd) - file.connectStart || file.connectEnd - file.connectStart); // HTTP/3 does both at once.
    else if (file !== page) near(file.responseStart - file.requestStart);
    if (!came(file)) continue; // The page hadn't changed, so only the way was measured.
    size += file.encodedBodySize;
    took += Math.max(0, file.responseEnd - Math.max(until, file.responseStart)); // Only while something was coming. A visitor also reads.
    until = Math.max(until, file.responseEnd);
  }
  if (size > 5_000) soFar = size / Math.max(1, took); // Bytes a millisecond are kilobytes a second.
  if (size > ENOUGH * 1000) speed = soFar;
  // On an old connection there's only the page's own answer to go by, until the next one is here. But the server may have kept it waiting.
  // Of a page that hasn't changed Safari says only when it was here: after the way was gone some three times.
  guess = page ? (page.responseStart > page.requestStart ? page.responseStart - page.requestStart : page.responseEnd / 3) : 0;
}

/** good: everything. weak: the 3D scenes come late, one at a time, and not during a call. poor, or the data saver is on: still
 *  pictures in their place. */
export function line(): Line {
  look();
  const told = (navigator as { connection?: Told }).connection;
  const far = speed > FAST && speed < Infinity ? 0 : trip === Infinity ? guess : trip;
  if (told?.saveData || told?.effectiveType?.includes("2g") || far > TOO_FAR_MS || speed < TOO_SLOW) return "poor";
  if (told?.effectiveType === "3g" || far > FAR_MS || speed < SLOW || soFar < THIN) return "weak";
  return "good";
}

/** There and back, in milliseconds. 0: not known. */
export function trips(): number {
  look();
  return trip === Infinity ? 0 : trip;
}

/** How fast the page's own files came, in kilobytes a second. 0: not known. */
export function brought(): number {
  look();
  return speed === Infinity ? 0 : speed;
}

/** A file that didn't come through is asked for again. */
export async function fetched<T>(load: () => Promise<T>): Promise<T> {
  for (const wait of [700, 2500]) {
    try {
      return await load();
    } catch {
      await new Promise((done) => window.setTimeout(done, wait));
      await Promise.all([...document.querySelectorAll<HTMLLinkElement>("link[rel=stylesheet]")].filter((sheet) => !sheet.sheet).map(styledAgain));
    }
  }
  return load();
}

/** The build's own loader takes a stylesheet that has failed once for one that is there. */
function styledAgain(sheet: HTMLLinkElement) {
  const again = document.createElement("link");
  again.rel = "stylesheet";
  again.href = sheet.href;
  return new Promise<void>((done, fail) => {
    again.onload = () => (sheet.remove(), done());
    again.onerror = () => (again.remove(), fail(new Error(sheet.href)));
    document.head.append(again);
  });
}

const CALM_MS = { good: 0, weak: 1200, poor: 2500 };
const queue: (() => void)[] = [];
const late: (() => void)[] = []; // The scenes, on a weak line: after everything there is to read.
let calls = 0; // On the phone just now.
let timer = 0;

function next() {
  window.clearTimeout(timer);
  if (!queue.length && !late.length) return;
  if (document.readyState !== "complete" || (calls && line() !== "good")) return;
  timer = window.setTimeout(() => {
    const idle = window.requestIdleCallback ?? ((run: () => void) => window.setTimeout(run, 50));
    idle(() => {
      (queue.shift() ?? late.shift())?.();
      next();
    });
  }, CALM_MS[line()]);
}

/** Runs `act` when the first screen is done and nobody is on the phone, one thing after another. Gives what takes it back. */
export function onceFree(act: () => void, when: "soon" | "late" = "soon"): () => void {
  const list = when === "late" ? late : queue;
  list.push(act);
  next();
  return () => {
    const at = list.indexOf(act);
    if (at >= 0) list.splice(at, 1);
  };
}

const SLOW_START_MS = 50; // A good phone brings the page to life in 30.
const CALLING_MS = 6_000;
let startedAt = 0;
let slowPhone = false;
let calledAt = -Infinity;

/** How long the page takes to come to life tells how fast this phone is. */
export const starts = () => void (startedAt = performance.now());
export const isUp = () => void (slowPhone = performance.now() - startedAt > SLOW_START_MS);

/** He is being called, until he is heard. */
export const called = (on: boolean) => void (calledAt = on ? performance.now() : -Infinity);

/** Between the steps of building a scene. Meanwhile a tap is answered, and on a slow phone a call that begins goes first, for a while. */
export async function rest() {
  await breath();
  while (slowPhone && performance.now() - calledAt < CALLING_MS) await new Promise((done) => window.setTimeout(done, 150));
}

/** While a call is on, a weak line is the call's alone. */
export function onThePhone(on: boolean) {
  calls = Math.max(0, calls + (on ? 1 : -1));
  next();
}

if (typeof document !== "undefined") window.addEventListener("load", next);
