import { seamless } from "./seamless.ts"; // With its ending, for the tests that run without a bundler.

export type PcmPlayer = {
  push: (samples: Int16Array) => void;
  /** All of his line is here, so there's nothing more to wait for. */
  all: () => void;
  flush: () => void;
  stop: () => void;
  /** Quiet at once, with his place kept. What is pushed meanwhile waits too. */
  hold: () => void;
  /** On from the start of the phrase he was in. */
  carryOn: () => void;
  /** Quieter, while it's found out who spoke over him. */
  duck: (on: boolean) => void;
  /** Seconds still to be heard. */
  left: () => number;
  playing: () => boolean;
  level: () => number;
  /** How loud he was in the 40 ms before a moment of the sound's own clock, as it left the speaker. */
  levelAt: (time: number) => number;
  /** Seconds of him that are here and weren't heard yet. */
  rest: () => number;
  /** The holes in lines that came too slowly, so far: how many, and how many seconds together. */
  holes: () => { count: number; seconds: number };
  onIdle: (handler: (() => void) | null) => void;
};

let brought: AudioContext | null = null;

/** For the next call: one that was made in a tap before this code was here. */
export function bringSound(context: AudioContext) {
  brought = context;
}

export function audioContext(): AudioContext {
  const context = brought ?? new AudioContext();
  brought = null;
  const wake = () => void wakeUp(context);
  document.addEventListener("visibilitychange", wake);
  context.addEventListener("statechange", () => context.state === "closed" && document.removeEventListener("visibilitychange", wake));
  return context;
}

const STILL_MS = 400;
const pause = (ms: number) => new Promise<void>((done) => window.setTimeout(done, ms));

/** After the phone was locked, some iPhones say that the sound is running while its clock stands still, and nothing is heard. */
async function wakeUp(context: AudioContext) {
  const at = context.currentTime;
  await pause(STILL_MS);
  if (document.hidden || context.state !== "running" || context.currentTime !== at) return;
  await Promise.race([context.suspend(), pause(STILL_MS)]).catch(() => undefined);
  await context.resume().catch(() => undefined);
}

const BACK_SECONDS = 1; // How far back he may go to find the start of his phrase.
const GAP_SECONDS = 0.04;
const FADE_SECONDS = 0.015;
const DUCKED = 0.2; // 14 decibels. Still heard, and what comes back of him is gone from the microphone.
const CUSHION = 0.3; // Seconds of him that are here before he begins. After a hole in his line there must be more.
const MOST_CUSHION = 1;
const SLICE = 0.01; // Of a second. How finely his loudness is kept.

/** Where to pick up again: the quietest moment in the last second before `at`, so he doesn't start inside a word. */
export function phraseStart(samples: Int16Array, at: number, rate: number): number {
  const gap = Math.round(GAP_SECONDS * rate);
  const from = Math.max(0, at - Math.round(BACK_SECONDS * rate));
  let best = from;
  let least = Infinity;
  for (let start = from; start + gap <= at; start += gap >> 1) {
    let sum = 0;
    for (let i = start; i < start + gap; i++) sum += Math.abs(samples[i]);
    if (sum <= least) {
      least = sum;
      best = start;
    }
  }
  return best;
}

export function pcmPlayer(context: AudioContext, rate: number): PcmPlayer {
  let next = 0;
  const sources: AudioBufferSourceNode[] = [];
  let said: { samples: Int16Array; startAt: number }[] = []; // What is playing or to come, and the last second before it.
  let waiting: Int16Array[] | null = null; // While he is held.
  let held = 0; // Seconds he still had to say then.
  let early: Int16Array[] = []; // Here, but not enough yet to begin.
  let cushion = CUSHION;
  let inLine = false; // Some of his line has been put in the queue, and not all of it is here.
  let idle: (() => void) | null = null;
  let past: { loud: Float32Array; from: number; to: number }[] = []; // How loud he was, for the last second or two.
  let volumes = [{ from: 0, by: 1 }];
  const holes = { count: 0, seconds: 0 };
  const joined = seamless(rate, context.sampleRate);
  const meter = context.createAnalyser();
  meter.fftSize = 2048;
  const volume = context.createGain();
  meter.connect(volume);
  volume.connect(context.destination);
  const wave = new Uint8Array(meter.fftSize);

  function notifyIdle() {
    if (!playing()) idle?.();
  }

  const playing = () => waiting !== null || sources.length > 0 || early.length > 0;
  const seconds = (parts: Int16Array[]) => parts.reduce((sum, part) => sum + part.length, 0) / rate;

  function push(samples: Int16Array) {
    if (!samples.length) return;
    if (waiting) {
      waiting.push(samples);
      held += samples.length / rate;
      return;
    }
    if (sources.length > 0) return play(samples);
    early.push(samples);
    if (seconds(early) >= cushion) begin();
  }

  function begin() {
    if (!early.length) return;
    const hole = context.currentTime - next;
    if (inLine && next > 0 && hole > 0) {
      // The line was slower than he speaks. A pause now, and then on, is better than a stutter all along.
      holes.count += 1;
      holes.seconds += hole;
      cushion = Math.min(MOST_CUSHION, 2 * cushion + hole / 2);
    }
    inLine = true;
    early.splice(0).forEach(play);
  }

  function all() {
    begin();
    inLine = false;
  }

  function play(samples: Int16Array) {
    if (next < context.currentTime + 0.02) {
      joined.afresh();
      next = Math.ceil((context.currentTime + 0.02) * context.sampleRate) / context.sampleRate;
    }
    const sound = joined.next(samples);
    if (!sound.length) return;
    const buffer = context.createBuffer(1, sound.length, context.sampleRate);
    buffer.getChannelData(0).set(sound);
    const source = context.createBufferSource();
    source.buffer = buffer;
    source.connect(meter);
    const startAt = next;
    source.start(startAt);
    next = startAt + buffer.duration;
    const recent = context.currentTime - 2 * BACK_SECONDS;
    said = said.filter((part) => part.startAt + part.samples.length / rate > recent);
    said.push({ samples, startAt });
    past = past.filter((part) => part.to > recent);
    past.push({ loud: loudness(samples), from: startAt, to: next });
    sources.push(source);
    const ended = () => {
      const index = sources.indexOf(source);
      if (index < 0) return;
      sources.splice(index, 1);
      notifyIdle();
    };
    source.onended = ended;
    // Some browsers now and then don't say that a sound has ended, and the call would wait for it.
    const check = () => {
      if (!sources.includes(source) || context.state === "closed") return;
      if (context.currentTime > startAt + buffer.duration + 0.3) ended();
      else window.setTimeout(check, 500);
    };
    window.setTimeout(check, (startAt - context.currentTime + buffer.duration) * 1000 + 500);
  }

  /** The mean square of each hundredth of a second. */
  function loudness(samples: Int16Array): Float32Array {
    const size = Math.round(SLICE * rate);
    return Float32Array.from({ length: Math.ceil(samples.length / size) }, (_, slice) => {
      let sum = 0;
      for (let i = slice * size; i < Math.min(samples.length, (slice + 1) * size); i++) sum += (samples[i] / 32768) ** 2;
      return sum / size;
    });
  }

  function silence(at: number) {
    for (const source of sources.splice(0)) {
      try {
        source.stop(at);
      } catch {
        // Already stopped.
      }
    }
    const from = Math.max(at, context.currentTime);
    past = past.filter((part) => part.from < from);
    past.forEach((part) => (part.to = Math.min(part.to, from)));
    next = 0;
  }

  /** At once, or gliding there so that it doesn't click. */
  function setVolume(by: number, glide: boolean) {
    volume.gain.cancelScheduledValues(0);
    if (glide) volume.gain.setTargetAtTime(by, context.currentTime, FADE_SECONDS);
    else volume.gain.value = by;
    volumes = [...volumes.slice(-3), { from: context.currentTime, by }];
  }

  function flush() {
    silence(0);
    said = [];
    early = [];
    waiting = null;
    inLine = false;
    setVolume(1, false);
  }

  function hold() {
    if (waiting) return;
    const heardTo = context.currentTime - (context.outputLatency || 0); // The speaker is a little behind.
    const all = new Int16Array(said.reduce((sum, part) => sum + part.samples.length, 0));
    let length = 0;
    let at = 0;
    for (const { samples, startAt } of said) {
      all.set(samples, length);
      if (startAt < heardTo) at = length + Math.min(samples.length, Math.floor((heardTo - startAt) * rate));
      length += samples.length;
    }
    held = (length - at) / rate + seconds(early);
    waiting = [...(at < length ? [all.slice(phraseStart(all, at, rate))] : []), ...early.splice(0)];
    setVolume(0, true);
    silence(context.currentTime + 5 * FADE_SECONDS);
    said = [];
  }

  function carryOn() {
    if (!waiting) return;
    const parts = waiting;
    waiting = null;
    setVolume(1, false);
    parts.forEach(play);
    notifyIdle();
  }

  return {
    push,
    all,
    flush,
    stop: flush,
    hold,
    carryOn,
    duck: (on) => {
      if (!waiting) setVolume(on ? DUCKED : 1, true);
    },
    left: () => (waiting ? held : 0),
    playing,
    level: () => {
      if (sources.length === 0) return 0;
      meter.getByteTimeDomainData(wave);
      let sum = 0;
      for (const sample of wave) sum += ((sample - 128) / 128) ** 2;
      return Math.min(1, Math.sqrt(sum / wave.length) * 4);
    },
    levelAt: (time) => {
      let sum = 0;
      for (let at = time - 3.5 * SLICE; at < time; at += SLICE) {
        const part = past.find(({ from, to }) => at >= from && at < to);
        if (part) sum += (part.loud[Math.floor((at - part.from) / SLICE)] ?? 0) * (volumes.findLast(({ from }) => from <= at)?.by ?? 1) ** 2;
      }
      return Math.min(1, Math.sqrt(sum / 4) * 4);
    },
    rest: () => (waiting ? held : (sources.length ? Math.max(0, next - context.currentTime) : 0) + seconds(early)),
    holes: () => ({ ...holes }),
    onIdle: (handler) => {
      idle = handler;
    },
  };
}
