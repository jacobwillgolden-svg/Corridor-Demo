// From frontend/: npm test
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { closest } from "../src/listen/closest.ts";
import { ears } from "../src/listen/ears.ts";
import { nearVoice, type Frame } from "../src/listen/near.ts";
import { CHUNK, speech } from "../src/listen/speech.ts";
import { work, type FromWorker, type ToWorker } from "../src/listen/worker.ts";

const file = (name: string): ArrayBuffer => {
  const bytes = readFileSync(new URL(`../${name}`, import.meta.url));
  return bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.length) as ArrayBuffer;
};
const SPEECH = file("src/listen/speech.bin");
const CLOSEST = file("src/listen/closest.bin");

/** A buzz at the pitch of a man, through the resonances of "ah" and "ee", three syllables a second. */
function madeUpVoice(seconds: number, loud = 0.2, rate = 16000): Float32Array {
  const ah = [[730, 90], [1090, 110], [2440, 160]];
  const ee = [[270, 60], [2290, 120], [3010, 170]];
  const kept = ah.map(() => [0, 0]);
  let phase = 0;
  const out = Float32Array.from({ length: Math.round(seconds * rate) }, (_, i) => {
    const t = i / rate;
    const w = 0.5 - 0.5 * Math.cos(2 * Math.PI * 2.1 * t);
    phase += (118 * (1 + 0.06 * Math.sin(2 * Math.PI * 1.3 * t))) / rate;
    let sound = phase >= 1 ? 1 : 0;
    phase %= 1;
    kept.forEach((last, k) => {
      const r = Math.exp((-Math.PI * (ah[k][1] * (1 - w) + ee[k][1] * w)) / rate);
      sound = sound * (1 - r) + 2 * r * Math.cos((2 * Math.PI * (ah[k][0] * (1 - w) + ee[k][0] * w)) / rate) * last[0] - r * r * last[1];
      last[1] = last[0];
      last[0] = sound;
    });
    return sound * Math.min(1, Math.max(0, Math.sin(2 * Math.PI * 3 * t) + 0.75));
  });
  const most = out.reduce((top, one) => Math.max(top, Math.abs(one)), 0);
  return out.map((one) => (one * loud) / most);
}

/** The same noise every time. */
function hiss(seconds: number, loud: number): Float32Array {
  let seed = 7;
  return Float32Array.from({ length: Math.round(seconds * 16000) }, () => {
    seed = (Math.imul(seed, 1103515245) + 12345) & 0x7fffffff;
    return loud * (seed / 0x3fffffff - 1);
  });
}

function answers(sound: Float32Array): number[] {
  const net = speech(SPEECH);
  return Array.from({ length: Math.floor(sound.length / CHUNK) }, (_, i) => net.hear(sound.subarray(i * CHUNK, (i + 1) * CHUNK)));
}

test("the speech network answers as the original does", () => {
  // What its makers' own version says of the same two seconds.
  const original = [0.57, 0.66, 0.72, 0.92, 0.99, 0.99, 0.99, 0.93, 0.63, 0.96, 0.95, 0.94, 0.96, 0.97, 0.97, 0.97, 1, 0.96, 0.96, 0.98, 0.99, 0.98, 0.98, 0.98, 0.98, 0.98, 1, 0.99, 0.94, 0.96];
  const ours = answers(madeUpVoice(2));
  const apart = original.reduce((sum, wanted, i) => sum + Math.abs(ours[i] - wanted), 0) / original.length;
  assert.ok(apart < 0.05, `${apart.toFixed(3)} apart: ${ours.map((one) => one.toFixed(2)).join(" ")}`); // With one byte for each weight.
});

test("noise isn't speech to it, however loud", () => {
  for (const loud of [0.01, 0.1, 0.8]) assert.ok(Math.max(...answers(hiss(2, loud)).slice(3)) < 0.35, String(loud));
});

test("weights that are cut short aren't used", () => {
  assert.throws(() => speech(SPEECH.slice(0, -1)));
  assert.throws(() => closest(CLOSEST.slice(4)));
});

/** The worklet of the microphone, outside a browser. */
function microphone(rate: number) {
  const got: { pcm: ArrayBuffer; level: number }[] = [];
  const Base = class {
    port = { postMessage: (frame: { pcm: ArrayBuffer; level: number }) => got.push(frame) };
  };
  let Mic: (new () => { process(inputs: Float32Array[][]): boolean }) | undefined;
  new Function("sampleRate", "AudioWorkletProcessor", "registerProcessor", readFileSync(new URL("../public/live-mic.js", import.meta.url), "utf8"))(rate, Base, (_: string, found: typeof Mic) => (Mic = found));
  const mic = new Mic!();
  return (sound: Float32Array) => {
    for (let at = 0; at + 128 <= sound.length; at += 128) assert.equal(mic.process([[sound.subarray(at, at + 128)]]), true);
    return got;
  };
}
const tone = (hz: number, rate: number, loud = 0.5) => Float32Array.from({ length: rate }, (_, i) => loud * Math.sin((2 * Math.PI * hz * i) / rate));
const loudnessOf = (frames: { pcm: ArrayBuffer }[]) => {
  const samples = frames.slice(3).flatMap(({ pcm }) => [...new Int16Array(pcm)]);
  return Math.sqrt(samples.reduce((sum, one) => sum + (one / 32768) ** 2, 0) / samples.length);
};

for (const rate of [48000, 44100, 24000, 16000]) {
  test(`the microphone at ${rate} Hz: words stay, and cymbals don't come back as hiss`, () => {
    const frames = microphone(rate)(tone(1000, rate));
    assert.ok(frames.length === 24 || frames.length === 25, String(frames.length));
    assert.ok(frames.every(({ pcm }) => pcm.byteLength === 1280));
    for (const hz of [150, 1000, 3000, 6000]) assert.ok(Math.abs(loudnessOf(microphone(rate)(tone(hz, rate))) / 0.3536 - 1) < 0.05, String(hz));
    for (const hz of [9000, 11000, 15000]) if (hz < rate / 2) assert.ok(loudnessOf(microphone(rate)(tone(hz, rate))) < 0.001, String(hz));
  });
}

test("bass counts little for how loud a voice is", () => {
  const level = (hz: number) => microphone(48000)(tone(hz, 48000)).at(-1)!.level;
  assert.ok(level(60) < level(800) / 10);
});

const frame = (level: number, more: Partial<Frame> = {}): Frame => ({ level, talking: false, his: 0, lingers: false, ...more });

test("with loudness alone, a quiet room is as it was, and a song that plays when the call begins opens no turn", () => {
  const quiet = nearVoice();
  for (let i = 0; i < 40; i++) assert.equal(quiet.frame(frame(0.004)), false);
  assert.equal(quiet.frame(frame(0.09)), true);
  const loud = nearVoice();
  for (let i = 0; i < 100; i++) assert.equal(loud.frame(frame(0.3 + 0.15 * Math.sin(i))), false, String(i));
});

test("the networks decide once they are there, and what he says himself still has to be beaten", () => {
  const near = nearVoice();
  for (let i = 0; i < 20; i++) near.frame(frame(0.3, { sure: 0.02 }));
  assert.equal(near.frame(frame(0.9, { sure: 0.05 })), false, "loud, and not the caller");
  assert.equal(near.frame(frame(0.3, { sure: 0.9 })), true, "no louder than the song, and the caller");
  assert.equal(near.frame(frame(0.3, { sure: 0.9, his: 0.5, lingers: true })), false, "the clerk's own voice");
});

test("in a quiet room somebody a metre away is heard to the end, and a neighbour doesn't keep their turn open", () => {
  const goesOn = (level: number) => {
    const near = nearVoice();
    for (let i = 0; i < 60; i++) near.frame(frame(0.004, { sure: 0.02 }));
    for (let i = 0; i < 20; i++) near.frame(frame(0.3, { sure: 0.9, anybody: 0.95, talking: i > 0 }));
    return near.frame(frame(level, { sure: 0.1, anybody: 0.95, talking: true }));
  };
  assert.equal(goesOn(0.12), true, "their own voice, a little lower");
  assert.equal(goesOn(0.05), false, "far lower: that's somebody else");
});

test("without the networks the \"s\" that a word begins with isn't learned as the room", () => {
  const near = nearVoice();
  for (let i = 0; i < 40; i++) near.frame(frame(0.004));
  for (let i = 0; i < 12; i++) near.frame(frame(0.3, { over: new Int16Array(640) })); // He's held, and there's no pitch in it yet.
  assert.equal(near.frame(frame(0.2)), true);
});

test("it's noisy when the room is nearly as loud as they are", () => {
  const says = (room: number, voice: number) => {
    const near = nearVoice();
    for (let i = 0; i < 60; i++) near.frame(frame(room, { sure: 0.02 }));
    for (let i = 0; i < 20; i++) near.frame(frame(voice, { sure: 0.95, talking: i > 0 }));
    return near.noisy();
  };
  assert.equal(says(0.004, 0.4), false);
  assert.equal(says(0.004, 0.05), false, "a low voice in a quiet room");
  assert.equal(says(0.2, 0.5), true);
});

/** A worker on this thread. `act` stands in for the code in it. */
function workerThat(act: (message: ToWorker, answer: (message: FromWorker) => void) => void) {
  const made: { ended: boolean }[] = [];
  (globalThis as Record<string, unknown>).Worker = class {
    onmessage: ((event: { data: FromWorker }) => void) | null = null;
    ended = false;
    constructor() {
      made.push(this);
    }
    postMessage(message: ToWorker) {
      act(message, (data) => this.ended || this.onmessage?.({ data }));
    }
    terminate() {
      this.ended = true;
    }
  };
  return made;
}
const listenTo = (count: number, load = true) => {
  const given: string[] = [];
  const ear = ears(({ level }, known) => given.push(known ? `${level}:${known.sure}` : `${level}`));
  if (load) ear.load();
  for (let level = 1; level <= count; level++) ear.hear({ pcm: new ArrayBuffer(1280), level, his: 0 });
  return { given, ear };
};

test("without the networks every frame goes on at once", () => {
  const made = workerThat(() => undefined);
  assert.deepEqual(listenTo(3, false).given, ["1", "2", "3"], "before they are asked for");
  assert.deepEqual(listenTo(3).given, ["1", "2", "3"], "while they load");
  assert.equal(made.length, 1);
  workerThat((message, answer) => "speech" in message && answer({ state: "too slow" }));
  assert.deepEqual(listenTo(3).given, ["1", "2", "3"], "on a phone that is too slow for them");
});

test("with them each frame goes on with its answer", () => {
  workerThat((message, answer) => answer("speech" in message ? { state: "used" } : { sure: 0.5, anybody: 0.9 }));
  assert.deepEqual(listenTo(3).given, ["1:0.5", "2:0.5", "3:0.5"]);
});

test("if they fall behind, nothing is lost and the page goes on without them", () => {
  const before = performance.now;
  let [time, answered] = [0, 0];
  performance.now = () => time;
  const made = workerThat((message, answer) => ("speech" in message ? answer({ state: "used" }) : ++answered <= 2 && answer({ sure: 0.5, anybody: 0.9 })));
  const given: string[] = [];
  let state = "";
  const ear = ears(({ level }, known) => given.push(known ? `${level}:${known.sure}` : `${level}`), (now) => (state = now));
  ear.load();
  for (let level = 1; level <= 60; level++, time += 40) ear.hear({ pcm: new ArrayBuffer(1280), level, his: 0 });
  performance.now = before;
  assert.deepEqual(given, ["1:0.5", "2:0.5", ...Array.from({ length: 58 }, (_, i) => `${i + 3}`)]);
  assert.equal(made[0].ended, true);
  assert.equal(state, "too slow");
  ear.close();
});

test("a moment in which the page was busy says nothing about them", () => {
  const before = performance.now;
  let time = 0;
  performance.now = () => time;
  const answers: (() => void)[] = [];
  const made = workerThat((message, answer) => ("speech" in message ? answer({ state: "used" }) : void answers.push(() => answer({ sure: 0.5, anybody: 0.9 }))));
  const given: string[] = [];
  const ear = ears(({ level }, known) => given.push(known ? `${level}:${known.sure}` : `${level}`));
  ear.load();
  const hear = (from: number, to: number) => {
    for (let level = from; level <= to; level++) ear.hear({ pcm: new ArrayBuffer(1280), level, his: 0 });
  };
  hear(1, 20); // All that the microphone took in 0.8 s, at once.
  time += 100;
  answers.splice(0).forEach((act) => act());
  assert.deepEqual(given, Array.from({ length: 20 }, (_, i) => `${i + 1}:0.5`));
  hear(21, 21); // And once the page was busy before it could read the answer. That frame goes on without, and the next ones don't get its answer.
  time += 400;
  hear(22, 22);
  answers.splice(0).forEach((act) => act());
  hear(23, 23);
  answers.splice(0).forEach((act) => act());
  performance.now = before;
  assert.deepEqual(given.slice(20), ["21", "22", "23:0.5"]);
  assert.equal(made[0].ended, false);
  ear.close();
});

test("a worker whose own file didn't come through is asked for again", () => {
  const before = globalThis.setTimeout;
  const waits: number[] = [];
  Object.assign(globalThis, { setTimeout: (run: () => void, ms: number) => (waits.push(ms), run(), 0) });
  const tell: string[] = [];
  let [made, comes] = [0, 3];
  (globalThis as Record<string, unknown>).Worker = class {
    onmessage: ((event: { data: FromWorker }) => void) | null = null;
    onerror: (() => void) | null = null;
    n = ++made;
    postMessage() {
      if (this.n < comes) this.onerror?.();
      else if (this.n === comes) this.onmessage?.({ data: { state: "used" } });
    }
    terminate() {}
  };
  ears(() => undefined, (state) => tell.push(state)).load();
  assert.deepEqual([made, waits, tell], [3, [1000, 4000], ["used"]]);
  [made, comes] = [0, 99];
  ears(() => undefined, (state) => tell.push(state)).load();
  assert.deepEqual([made, tell], [4, ["used", "didn't come"]]);
  globalThis.setTimeout = before;
});

test("the worker fetches both, and says when it can't have them or the phone is too slow", async () => {
  const says = async (fetch: (url: string) => Promise<unknown>, now?: () => number) => {
    const before = [globalThis.fetch, performance.now, globalThis.setTimeout] as const;
    Object.assign(globalThis, { fetch, setTimeout: (run: () => void) => queueMicrotask(run) }); // Nobody waits here before he asks again.
    if (now) performance.now = now;
    const heard: FromWorker[] = [];
    const scope: Parameters<typeof work>[0] = { onmessage: null, postMessage: (message) => heard.push(message) };
    work(scope);
    await (scope.onmessage!({ data: { speech: "speech", closest: "closest" } }) as unknown as Promise<void>);
    [globalThis.fetch, performance.now, globalThis.setTimeout] = before;
    for (let i = 0; i < 4; i++) scope.onmessage!({ data: { pcm: new ArrayBuffer(1280), his: 0 } });
    return heard;
  };
  const both = async (url: string) => ({ ok: true, arrayBuffer: async () => (url === "speech" ? SPEECH : CLOSEST) });
  const heard = await says(both);
  assert.deepEqual(heard[0], { state: "used" });
  assert.equal(heard.length, 5, "an answer for each frame");
  let asked = 0;
  const atLast = (url: string) => (++asked < 5 ? Promise.reject(new Error("no line")) : both(url));
  assert.deepEqual((await says(atLast))[0], { state: "used" }, "a file that doesn't come through is asked for again");
  asked = 0;
  assert.deepEqual(await says(async () => (++asked, { ok: false, status: 404, arrayBuffer: async () => new ArrayBuffer(9) })), [{ state: "didn't come" }]);
  assert.equal(asked, 8, "but not for ever");
  assert.deepEqual(await says(async () => Promise.reject(new Error("no line"))), [{ state: "didn't come" }]);
  let time = 0;
  assert.deepEqual(await says(both, () => (time += 20)), [{ state: "too slow" }]);
});

test("networks that came in the middle of a word start afresh in the first silence", async () => {
  // Else the second one had the wrong idea of the room, and the caller's next sentence wasn't heard at all.
  const sound = Int16Array.from([...madeUpVoice(0.7), ...new Float32Array(24000), ...madeUpVoice(1.2)], (one) => one * 32767);
  const answers = async (from: number) => {
    const before = globalThis.fetch;
    globalThis.fetch = (async (url: string) => ({ ok: true, arrayBuffer: async () => (url === "speech" ? SPEECH : CLOSEST) })) as unknown as typeof fetch;
    const heard: number[] = [];
    const scope: Parameters<typeof work>[0] = { onmessage: null, postMessage: (message) => "sure" in message && heard.push(message.sure) };
    work(scope);
    await (scope.onmessage!({ data: { speech: "speech", closest: "closest" } }) as unknown as Promise<void>);
    globalThis.fetch = before;
    for (let at = from; at + 640 <= sound.length; at += 640) scope.onmessage!({ data: { pcm: sound.slice(at, at + 640).buffer, his: 0 } });
    return heard.slice(-25);
  };
  const [whole, middle] = [await answers(10240), await answers(5120)]; // From the silence on, or from the middle of the word before it.
  const apart = whole.reduce((sum, sure, i) => sum + Math.abs(sure - middle[i]), 0) / whole.length;
  assert.ok(apart < 0.03, String(apart));
});
