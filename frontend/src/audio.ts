export type PcmPlayer = {
  push: (pcm: Uint8Array) => void;
  flush: () => void;
  stop: () => void;
  /** Quiet at once, with his place kept. What is pushed meanwhile waits too. */
  hold: () => void;
  /** On from the start of the phrase he was in. */
  carryOn: () => void;
  /** Seconds still to be heard. */
  left: () => number;
  playing: () => boolean;
  level: () => number;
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
  let idle: (() => void) | null = null;
  const meter = context.createAnalyser();
  meter.fftSize = 2048; // About as long as a frame from the microphone, which his loudness is set against.
  const volume = context.createGain();
  meter.connect(volume);
  volume.connect(context.destination);
  const wave = new Uint8Array(meter.fftSize);

  function notifyIdle() {
    if (sources.length === 0 && !waiting) idle?.();
  }

  function push(pcm: Uint8Array) {
    if (pcm.byteLength < 2) return;
    play(new Int16Array(pcm.buffer, pcm.byteOffset, Math.floor(pcm.byteLength / 2)));
  }

  function play(samples: Int16Array) {
    if (waiting) {
      waiting.push(samples);
      held += samples.length / rate;
      return;
    }
    const buffer = context.createBuffer(1, samples.length, rate);
    const channel = buffer.getChannelData(0);
    for (let i = 0; i < samples.length; i++) {
      channel[i] = samples[i] / 32768;
    }
    const source = context.createBufferSource();
    source.buffer = buffer;
    source.connect(meter);
    const startAt = Math.max(context.currentTime + 0.02, next);
    source.start(startAt);
    next = startAt + buffer.duration;
    said = said.filter((part) => part.startAt + part.samples.length / rate > context.currentTime - 2 * BACK_SECONDS);
    said.push({ samples, startAt });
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

  function silence(at: number) {
    for (const source of sources.splice(0)) {
      try {
        source.stop(at);
      } catch {
        // Already stopped.
      }
    }
    next = 0;
  }

  function flush() {
    silence(0);
    said = [];
    waiting = null;
    volume.gain.cancelScheduledValues(0);
    volume.gain.value = 1;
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
    held = (length - at) / rate;
    waiting = at < length ? [all.slice(phraseStart(all, at, rate))] : [];
    volume.gain.setTargetAtTime(0, context.currentTime, FADE_SECONDS);
    silence(context.currentTime + 5 * FADE_SECONDS);
    said = [];
  }

  function carryOn() {
    if (!waiting) return;
    const parts = waiting;
    waiting = null;
    volume.gain.cancelScheduledValues(0);
    volume.gain.value = 1;
    parts.forEach(play);
    notifyIdle();
  }

  return {
    push,
    flush,
    stop: flush,
    hold,
    carryOn,
    left: () => (waiting ? held : 0),
    playing: () => waiting !== null || sources.length > 0,
    level: () => {
      if (sources.length === 0) return 0;
      meter.getByteTimeDomainData(wave);
      let sum = 0;
      for (const sample of wave) sum += ((sample - 128) / 128) ** 2;
      return Math.min(1, Math.sqrt(sum / wave.length) * 4);
    },
    onIdle: (handler) => {
      idle = handler;
    },
  };
}
