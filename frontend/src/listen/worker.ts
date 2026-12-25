/** Runs the two networks away from the page and from the sound, so a slow phone stutters in neither. */
import { closest, type Closest } from "./closest.ts";
import { CHUNK, speech, type Speech } from "./speech.ts";

/** Where the weights are. Then each frame of the microphone, 16 kHz and 16 bits, and how loud the clerk was meanwhile. */
export type ToWorker = { speech: string; closest: string } | { pcm: ArrayBuffer; his: number };
/** What became of them: they are used, this phone is too slow for them, or they didn't come. */
export type State = "used" | "too slow" | "didn't come";
/** Then, for each frame, how sure they are that somebody speaks close by, and that anybody does at all. */
export type FromWorker = { state: State } | { sure: number; anybody: number };

type Scope = { onmessage: ((event: { data: ToWorker }) => void) | null; postMessage: (message: FromWorker) => void };

const TRIES = 12;
const MOST_MS = 14; // Of the 32 ms that each of them lasts. A browser without its fast compiler may need far more.
const NOBODY = 0.1;
const AGAIN_MS = [1_000, 4_000, 15_000]; // On a weak line now and then a file doesn't come through.
const DULL_CHUNKS = 62; // Two seconds. Music dulls the first network's memory, so it starts afresh while nobody speaks.

async function load(url: string): Promise<ArrayBuffer> {
  for (const wait of AGAIN_MS) {
    const found = await fetch(url, { priority: "low" } as RequestInit).then((answer) => (answer.ok ? answer.arrayBuffer() : null)).catch(() => null);
    if (found) return found;
    await new Promise((done) => setTimeout(done, wait));
  }
  return (await fetch(url)).arrayBuffer();
}

/** Whether this phone keeps up with them. */
function fast(anybody: Speech, caller: Closest): boolean {
  const noise = Float32Array.from({ length: CHUNK }, (_, i) => 0.1 * Math.sin(i * i));
  let best = Infinity;
  for (let i = 0; i < TRIES; i++) {
    const from = performance.now();
    anybody.hear(noise);
    caller.hear(anybody.about, 0);
    best = Math.min(best, performance.now() - from);
  }
  return best <= MOST_MS;
}

export function work(scope: Scope) {
  let anybody: Speech | null = null;
  let caller: Closest | null = null;
  const chunk = new Float32Array(CHUNK);
  let filled = 0;
  let sure = 0;
  let any = 0;
  let quiet = 0;
  let since = 0;
  let settled = false; // They may have come in the middle of a word, and got the wrong idea of the room. They start again in the first silence.

  scope.onmessage = async ({ data }) => {
    if ("speech" in data) {
      let state: State = "didn't come"; // Then the page goes by loudness, as it did before.
      try {
        const files = await Promise.all([load(data.speech), load(data.closest)]);
        state = fast(speech(files[0]), closest(files[1])) ? "used" : "too slow";
        if (state === "used") [anybody, caller] = [speech(files[0]), closest(files[1])];
      } catch {
        // Said below.
      }
      scope.postMessage({ state });
      return;
    }
    if (!anybody || !caller) return;
    for (const sample of new Int16Array(data.pcm)) {
      chunk[filled++] = sample / 32768;
      if (filled < CHUNK) continue;
      filled = 0;
      any = anybody.hear(chunk);
      quiet = any < NOBODY ? quiet + 1 : 0;
      sure = caller.hear(anybody.about, data.his);
      if (++since > (settled ? DULL_CHUNKS : 0) && quiet > 5) {
        anybody.forget();
        if (!settled) caller.forget();
        settled = true;
        since = 0;
      }
    }
    scope.postMessage({ sure, anybody: any });
  };
}

declare const WorkerGlobalScope: (new () => object) | undefined;
if (typeof WorkerGlobalScope !== "undefined" && self instanceof WorkerGlobalScope) work(self as unknown as Scope);
