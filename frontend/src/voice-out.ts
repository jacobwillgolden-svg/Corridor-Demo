import { pcmPlayer } from "./audio";

/** Everything the clerk says, in order: his sound from the server, and lines without sound, up for as long as they take to read. */
export type VoiceOut = {
  pcm: (bytes: Uint8Array) => void;
  line: (text: string) => void;
  /** Run this once everything before it has been heard, such as showing the next caption. */
  then: (act: () => void) => void;
  flush: () => void;
  /** Quiet at once, with his place kept, until he carries on or is flushed. */
  hold: () => void;
  carryOn: () => void;
  /** Seconds he still had to say when he was held. */
  left: () => number;
  busy: () => boolean;
  /** How loud he is now, 0 to 1. */
  level: () => number;
  onIdle: (handler: () => void) => void;
};

const READ_MS = 60; // A letter.

/** A line whose sound didn't come. The browser's own voice is never used: it sounds like a machine from 1995. */
function readLine(text: string, done: () => void): () => void {
  const timer = window.setTimeout(done, 600 + text.length * READ_MS);
  return () => window.clearTimeout(timer);
}

export function voiceOut(context: AudioContext, rate: number): VoiceOut {
  const player = pcmPlayer(context, rate);
  const queue: (Uint8Array | string | (() => void))[] = [];
  let stopLine: (() => void) | null = null;
  let idle: () => void = () => undefined;

  const busy = () => queue.length > 0 || stopLine !== null || player.playing();

  function next() {
    while (!stopLine && queue.length > 0) {
      const item = queue[0];
      if (item instanceof Uint8Array) {
        queue.shift();
        player.push(item);
        continue;
      }
      if (player.playing()) return;
      queue.shift();
      if (typeof item === "function") {
        item();
      } else {
        stopLine = readLine(item, () => {
          stopLine = null;
          next();
        });
      }
    }
    if (!busy()) idle();
  }
  player.onIdle(next);

  return {
    pcm: (bytes) => {
      queue.push(bytes);
      next();
    },
    line: (text) => {
      queue.push(text);
      next();
    },
    then: (act) => {
      queue.push(act);
      next();
    },
    flush: () => {
      queue.length = 0;
      stopLine?.();
      stopLine = null;
      player.flush();
    },
    hold: () => player.hold(),
    carryOn: () => {
      player.carryOn();
      next();
    },
    left: () => player.left() + queue.reduce((sum, item) => sum + (item instanceof Uint8Array ? item.length / 2 / rate : 0), 0),
    busy,
    level: () => player.level(),
    onIdle: (handler) => {
      idle = handler;
    },
  };
}
