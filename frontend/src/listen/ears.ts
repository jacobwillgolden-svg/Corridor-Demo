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

const LATE = 8; // Frames that may wait for an answer. After a third of a second the page goes on without, for the rest of the call.

/** `tell` hears what became of the networks, for the record of the call. */
export function ears(give: (frame: Frame, known?: Known) => void, tell: (state: State) => void = () => undefined): Ears {
  let worker: Worker | null = null;
  let ready = false;
  let waiting: Frame[] = [];

  const stop = () => {
    worker?.terminate();
    ready = false;
  };
  const without = () => {
    stop();
    waiting.splice(0).forEach((frame) => give(frame));
  };
  const ask = (message: ToWorker) => worker?.postMessage(message);

  return {
    hear(frame) {
      if (!ready) return give(frame);
      waiting.push(frame);
      ask({ pcm: frame.pcm, his: frame.his });
      if (waiting.length <= LATE) return;
      without();
      tell("too slow");
    },
    load() {
      if (worker) return;
      try {
        worker = new Worker(new URL("./worker.ts", import.meta.url), { type: "module" });
        worker.onerror = () => {
          if (!ready) tell("didn't come");
          without();
        };
        worker.onmessage = ({ data }: MessageEvent<FromWorker>) => {
          if ("state" in data) {
            ready = data.state === "used";
            if (!ready) stop();
            return tell(data.state);
          }
          const frame = waiting.shift();
          if (frame) give(frame, data);
        };
        ask({ speech: new URL("./speech.bin", import.meta.url).href, closest: new URL("./closest.bin", import.meta.url).href });
      } catch {
        without();
        tell("didn't come");
      }
    },
    close() {
      waiting = [];
      stop();
    },
  };
}
