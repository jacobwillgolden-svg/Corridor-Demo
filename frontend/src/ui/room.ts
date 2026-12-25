/** How good the visitor's connection is, and when there is room on it for what a call doesn't need.
 *
 * Safari on a phone tells a page nothing about its connection, so this goes by how long the page's own files took. */

export type Line = "good" | "weak" | "poor";

/** What the browser says, where it says anything. */
type Told = { saveData?: boolean; effectiveType?: string };

const FAR_MS = 180; // There and back. A phone with a good 4G signal needs about 50.
const TOO_FAR_MS = 450;
const SLOW = 120; // Kilobytes a second. The rest of the page and its scenes are most of a megabyte.
const TOO_SLOW = 35;

let trip = Infinity;
let speed = Infinity;

function look() {
  const files = [...performance.getEntriesByType("navigation"), ...performance.getEntriesByType("resource")] as PerformanceResourceTiming[];
  const sent = files.filter((file) => file.transferSize > 0 && file.responseEnd > 0);
  for (const file of sent) {
    if (file.connectEnd > file.connectStart) trip = Math.min(trip, (file.secureConnectionStart || file.connectEnd) - file.connectStart);
    if (file.responseStart > file.requestStart) trip = Math.min(trip, file.responseStart - file.requestStart);
  }
  // Only what came by itself says how fast it goes: the files the page needs first come together.
  const first = sent.filter((file) => file.name.includes("/assets/"));
  const size = first.reduce((sum, file) => sum + file.encodedBodySize, 0) / 1000;
  if (size > 40 && speed === Infinity) {
    const from = Math.min(...first.map((file) => file.requestStart)), to = Math.max(...first.map((file) => file.responseEnd));
    speed = size / Math.max(0.001, (to - from) / 1000);
  }
}

/** good: everything. weak: the 3D scenes come late, one at a time, and not during a call. poor, or the data saver is on: still
 *  pictures in their place. */
export function line(): Line {
  look();
  const told = (navigator as { connection?: Told }).connection;
  if (told?.saveData || told?.effectiveType?.includes("2g") || (trip > TOO_FAR_MS && trip < Infinity) || speed < TOO_SLOW) return "poor";
  if (told?.effectiveType === "3g" || (trip > FAR_MS && trip < Infinity) || speed < SLOW) return "weak";
  return "good";
}

/** There and back, in milliseconds. 0: not known. */
export function trips(): number {
  look();
  return trip === Infinity ? 0 : trip;
}

/** A file that didn't come through is asked for again. */
export async function fetched<T>(load: () => Promise<T>): Promise<T> {
  for (const wait of [700, 2500]) {
    try {
      return await load();
    } catch {
      await new Promise((done) => window.setTimeout(done, wait));
    }
  }
  return load();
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

/** While a call is on, a weak line is the call's alone. */
export function onThePhone(on: boolean) {
  calls = Math.max(0, calls + (on ? 1 : -1));
  next();
}

if (typeof document !== "undefined") window.addEventListener("load", next);
