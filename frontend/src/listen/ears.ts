/** Hands each frame of the microphone on with what the networks make of it, or at once and without while there are none. */
import type { FromWorker, State, ToWorker } from "./worker.ts";

/** `his` is how loud the clerk was playing. */
type Frame = { pcm: ArrayBuffer; level: number; his: number };
/** What the networks say of it: see worker.ts. */
export type Known = { sure: number; anybody: number };

export type Ears = {
  /** A frame of 40 ms. */
  hear: (frame: Frame) => void;
  /** Get the networks, a quarter of a megabyte. Until they are there, and if they never are, loudness has to do. */
  load: () => void;
  close: () => void;
};

const LATE_MS = 330; // For an answer. Then the page goes on without it.
const MOST_LATE = 5; // Times within ten seconds. Then this phone is too slow for them.
const LATELY_MS = 10_000;
const AGAIN_MS = [1_000, 4_000, 15_000]; // The worker's own file didn't come through.

/** `tell` hears what became of the networks, for the record of the call. */
export function ears(give: (frame: Frame, known?: Known) => void, tell: (state: State) => void = () => undefined): Ears {
  let worker: Worker | null = null;
  let ready = false;
  let closed = false;
  let waiting: { frame: Frame; since: number }[] = [];
  let gone = 0; // Frames that went on without their answer, which is still to come.
  let late: number[] = [];
  let lost = 0;
  let again = 0;

  const stop = () => {
    worker?.terminate();
    ready = false;
    gone = 0;
  };
  const without = () => waiting.splice(0).forEach(({ frame }) => give(frame));
  const ask = (message: ToWorker) => worker?.postMessage(message);

  function failed() {
    const used = ready;
    stop();
    without();
    if (closed || used || lost >= AGAIN_MS.length) return tell(used ? "too slow" : "didn't come");
    again = setTimeout(load, AGAIN_MS[lost++]);
  }

  function load() {
    try {
      worker = new Worker(new URL("./worker.ts", import.meta.url), { type: "module" });
      worker.onerror = failed;
      worker.onmessage = ({ data }: MessageEvent<FromWorker>) => {
        if ("state" in data) {
          ready = data.state === "used";
          if (!ready) stop();
          return tell(data.state);
        }
        if (gone) return void (gone -= 1);
        const first = waiting.shift();
        if (first) give(first.frame, data);
      };
      ask({ speech: new URL("./speech.bin", import.meta.url).href, closest: new URL("./closest.bin", import.meta.url).href });
    } catch {
      failed();
    }
  }

  return {
    hear(frame) {
      if (!ready) return give(frame);
      const now = performance.now();
      waiting.push({ frame, since: now });
      ask({ pcm: frame.pcm, his: frame.his });
      // By the clock. After a moment in which the page was busy, many frames come at once, and that says nothing about the networks.
      if (!waiting.length || now - waiting[0].since < LATE_MS) return;
      gone += waiting.length;
      without();
      late = [...late.filter((at) => now - at < LATELY_MS), now];
      if (late.length < MOST_LATE) return;
      stop();
      tell("too slow");
    },
    load() {
      if (!worker && !closed) load();
    },
    close() {
      closed = true;
      clearTimeout(again);
      waiting = [];
      stop();
    },
  };
}
