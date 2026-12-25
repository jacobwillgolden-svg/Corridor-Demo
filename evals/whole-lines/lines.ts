/** Does he finish his lines? He says them, nobody answers, and whatever stops him is a fault.
 *
 *     node evals/whole-lines/lines.ts <folder of sounds> <folder for the results> [<the page's folder>]
 *
 * The page's own call code plays him, in the made-up browser of evals/loud-room. README.md says what is in the folder of sounds.
 * DESK=before sends his voice as our server did until 25 December 2026: plain, and a kept line in one piece.
 * For each line: how much of it was heard, how often and how long he was quiet in the middle of it, and why. */
import { mkdirSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { PAGE, RATE, World, type Played } from "../loud-room/browser.ts";

const [from, into, page = PAGE] = process.argv.slice(2).map((path) => resolve(path));
const only = process.env.PART ? process.env.PART.split("/").map(Number) : [1, 1]; // "2/4": every fourth call, from the second.
const wanted = process.env.ONLY ? new RegExp(process.env.ONLY) : /./;
mkdirSync(into, { recursive: true });

const HIS_RATE = 24000;
const CALLS = Number(process.env.CALLS ?? 6); // Of each kind.
const TO_WORDS = 0.35; // Seconds: speech to text, which finds no words, because nobody has said any.
const SPOKEN = 10 ** (-26 / 20); // How loud a caller is at the microphone. Decibels below are under that.
const STREAMED = 6000; // Samples in a piece.
const BEFORE = process.env.DESK === "before";

/** What the line does to what the server sends: how much gets through, how late, and how often nothing does. */
type Link = { kbits: number; late: number; gaps?: { every: number; least: number; most: number } };
type Case = {
  name: string;
  /** Around the microphone: made here, or one of the recordings. */
  sound?: { kind: string; db: number };
  /** How much of his voice comes back into the microphone, and how much more now and then, for a moment. */
  echo?: number;
  bursts?: number;
  /** Or what a phone's echo canceller left of him, made by phones.py. */
  left?: string;
  /** The phone turns a quiet microphone up by itself. */
  gain?: boolean;
  link?: Link;
  /** The line was made before, so all of it is there at once. */
  kept?: boolean;
  /** Now and then the page is busy for so many seconds, as an older phone is while it draws. */
  busy?: number;
};

const WEAK: Link = { kbits: 330, late: 0.15, gaps: { every: 8, least: 0.5, most: 2.5 } };
const CASES: Case[] = [
  { name: "silence" },
  { name: "silence, volume turned up", gain: true },
  ...[-35, -25].flatMap((db) => [false, true].map((gain) => ({ name: `breathing ${db} dB${gain ? ", volume turned up" : ""}`, sound: { kind: "breath", db }, gain }))),
  ...[-25, -15].map((db) => ({ name: `a cable rubbing ${db} dB`, sound: { kind: "rustle", db } })),
  ...["typing", "chair", "door", "munching", "livingroom"].map((kind) => ({ name: `${kind} -20 dB`, sound: { kind, db: -20 } })),
  ...[0.02, 0.1, 0.4].map((echo) => ({ name: `his echo ${echo}`, echo })),
  ...[0.02, 0.1].map((echo) => ({ name: `his echo ${echo}, at times 0.3`, echo, bursts: 0.3 })),
  ...["phone-canceller-works", "phone-driven-hard", "phone-driven-hard-volume-control", "phone-moved-about", "no-canceller"].map((left) => ({ name: `loudspeaker: ${left.replace("phone-", "").replaceAll("-", " ")}`, left })),
  ...["music", "song", "talker"].map((kind) => ({ name: `${kind} -10 dB`, sound: { kind, db: -10 } })),
  ...[0.02, 0.1, 0.4].map((echo) => ({ name: `his echo ${echo}, the page busy for 0.3 s at times`, echo, busy: 0.3 })),
  { name: "weak line, new lines", link: { ...WEAK, gaps: undefined } },
  { name: "weak line, kept lines", link: { ...WEAK, gaps: undefined }, kept: true },
  { name: "very weak line, kept lines", link: { ...WEAK, kbits: 180, gaps: undefined }, kept: true },
  { name: "weak line with gaps, new lines", link: WEAK },
  { name: "good line with gaps, new lines", link: { ...WEAK, kbits: 4000 } },
  { name: "weak line with gaps, breathing -25 dB, volume turned up", link: WEAK, sound: { kind: "breath", db: -25 }, gain: true },
];

function dice(seed: number) {
  return () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const read = (path: string) => {
  const bytes = readFileSync(path);
  return new Float32Array(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.length));
};
const names = readdirSync(join(from, "clerk")).filter((name) => name.endsWith(".f32") && name !== "misheard.f32").sort();
/** His lines, as the server sends them. */
const LINES = names.map((name) => {
  const samples = read(join(from, "clerk", name));
  const half = new Int16Array(samples.length >> 1);
  for (let i = 0; i < half.length; i++) half[i] = Math.max(-1, Math.min(1, (samples[2 * i] + samples[2 * i + 1]) / 2)) * 32767;
  return { name: name.slice(0, -4), half };
});

/** Air on a microphone, or a cable on a shirt: noise that swells and goes. */
function made(kind: string, seconds: number, random: () => number): Float32Array {
  const out = new Float32Array(seconds * RATE);
  const [low, high] = kind === "breath" ? [500, 3500] : [150, 6000];
  const a = 1 - Math.exp((-2 * Math.PI * high) / RATE);
  const b = 1 - Math.exp((-2 * Math.PI * low) / RATE);
  let at = Math.floor((1 + 2 * random()) * RATE);
  while (at < out.length) {
    const length = Math.floor((kind === "breath" ? 0.6 + 0.7 * random() : 0.3 + 0.9 * random()) * RATE);
    let smooth = 0;
    let slow = 0;
    let grain = 1;
    for (let i = 0; i < length && at + i < out.length; i++) {
      smooth += a * (random() - 0.5 - smooth);
      slow += b * (smooth - slow);
      if (kind !== "breath" && i % 2400 === 0) grain = random() < 0.4 ? 0.1 : 0.4 + random();
      out[at + i] = (smooth - slow) * Math.sin((Math.PI * i) / length) * grain;
    }
    at += length + Math.floor((2 + 3 * random()) * RATE);
  }
  return out;
}

/** As loud as a voice would be, while there is something to hear. */
function set(sound: Float32Array, loud: number): Float32Array {
  const levels: number[] = [];
  for (let at = 0; at + 960 <= sound.length; at += 960) {
    let sum = 0;
    for (let i = at; i < at + 960; i++) sum += sound[i] * sound[i];
    levels.push(sum / 960);
  }
  const most = Math.max(...levels);
  const heard = levels.filter((level) => level > most / 1000);
  const by = loud / Math.sqrt(heard.reduce((sum, one) => sum + one, 0) / heard.length);
  return sound.map((one) => one * by);
}

/** As in evals/loud-room/calls.ts. */
function gainControl() {
  let gain = 1;
  let loud = 0;
  return (samples: Float32Array) => {
    let sum = 0;
    for (const sample of samples) sum += sample * sample;
    loud += (Math.sqrt(sum / samples.length) - loud) * 0.004;
    const wanted = Math.min(20, 0.09 / Math.max(0.0005, loud));
    gain += (wanted - gain) * (wanted < gain ? 0.01 : 0.0015);
    for (let i = 0; i < samples.length; i++) samples[i] *= gain;
  };
}

/** Which sample of the line a piece in the speaker's queue begins with: under 0 if the end of the line before is in it too. */
function placeOf({ samples, rate }: Played, line: Int16Array): number | null {
  const piece = { samples: rate === HIS_RATE ? samples : samples.filter((_, i) => i % (rate / HIS_RATE) === 0) }; // The speaker's rate is twice his.
  for (let look = 0; look < 20; look++) {
    let first = Math.floor((look * piece.samples.length) / 20);
    while (first < piece.samples.length && Math.abs(piece.samples[first]) < 0.005) first++;
    const mark = Array.from(piece.samples.subarray(first, first + 24), (one) => Math.round(one * 32768));
    if (mark.length < 24) return null;
    for (let at = 0; at + mark.length <= line.length; at++) {
      let i = 0;
      while (i < mark.length && line[at + i] === mark[i]) i++;
      if (i === mark.length) return at - first;
    }
  }
  return null;
}

type Said = { line: string; seconds: number; heard: number; pauses: number[]; again: number; begins: number; ends: number; why: string; stops: number };

function whatWasHeard(name: string, half: Int16Array, played: Played[], begun: number, until: number): Said {
  const got = new Uint8Array(half.length);
  let again = 0;
  const spans: [number, number][] = [];
  for (const piece of played) {
    const place = placeOf(piece, half);
    const count = Math.min(piece.samples.length, Math.max(0, Math.round((Math.min(piece.to, until) - piece.from) * piece.rate)));
    if (count <= 0) continue;
    spans.push([piece.from, piece.from + count / piece.rate]);
    const his = Math.round((count * HIS_RATE) / piece.rate);
    for (let i = Math.max(0, place ?? half.length); i < Math.min(half.length, (place ?? 0) + his); i++) {
      if (got[i]) again++;
      got[i] = 1;
    }
  }
  spans.sort((one, other) => one[0] - other[0]);
  const pauses: number[] = [];
  let end = spans[0]?.[0] ?? 0;
  for (const [start, stop] of spans) {
    if (start - end > 0.005) pauses.push(start - end);
    end = Math.max(end, stop);
  }
  // Of his voice. The silence between two sentences isn't missed, and can't be told from any other.
  let voiced = 0;
  let heard = 0;
  half.forEach((sample, i) => {
    if (Math.abs(sample) < 160) return;
    voiced += 1;
    heard += got[i];
  });
  heard /= voiced;
  return { line: name, seconds: half.length / HIS_RATE, heard, pauses, again: again / HIS_RATE, begins: (spans[0]?.[0] ?? until) - begun, ends: end - begun, why: "", stops: 0 };
}

async function run(kind: Case, number: number) {
  const random = dice(number * 7919 + kind.name.length * 31);
  const around = !kind.sound ? null : set(kind.sound.kind === "breath" || kind.sound.kind === "rustle" ? made(kind.sound.kind, 60, random) : read(join(from, "rooms", `${kind.sound.kind}.f32`)), SPOKEN * 10 ** (kind.sound.db / 20));
  const start = Math.floor(random() * (around?.length ?? 1));
  const leftOf = kind.left ? new Map(LINES.map(({ name }) => [name, read(join(from, "left", kind.left!, `${name}.f32`))])) : null;
  let speaks = LINES[0];
  let piece: Played | null = null; // What is in the speaker, and where in his line that is.
  let place = 0;
  const adjust = kind.gain ? gainControl() : null;
  const world = new World(page, {
    echo: kind.echo ?? 0,
    echoLate: 0.05,
    busy: kind.busy ? (seconds) => seconds > 2 && seconds % 1.7 < kind.busy! : undefined,
    air(at, samples) {
      for (let i = 0; i < samples.length; i++) samples[i] = 0.001 * (random() - 0.5) + (around ? around[(start + at + i) % around.length] : 0);
      if (leftOf) {
        const now = at / RATE;
        const latest = world.played.findLast(({ from }) => from <= now);
        if (latest && latest !== piece) [piece, place] = [latest, placeOf(latest, speaks.half) ?? -Infinity];
        const since = piece ? now - piece.from : 0;
        const first = Math.round((place / HIS_RATE + since) * RATE);
        const sound = leftOf.get(speaks.name)!;
        if (piece && now < piece.to + 0.1) for (let i = 0; i < samples.length; i++) samples[i] += sound[first + i] ?? 0;
      }
      adjust?.(samples);
      if (kind.bursts) world.room.echo = burst(at) ? kind.bursts : (kind.echo ?? 0); // The phone's own echo canceller slips for a moment.
    },
  });
  let nextBurst = (3 + 4 * random()) * RATE;
  const burst = (at: number) => {
    if (at > nextBurst + 0.35 * RATE) nextBurst = at + (3 + 4 * random()) * RATE;
    return at >= nextBurst;
  };

  // The connection. What is sent waits for what was sent before it.
  let free = 0;
  let gap = kind.link?.gaps ? (1 + random()) * kind.link.gaps.every : Infinity;
  const sends = (message: Record<string, unknown> | ArrayBuffer) => {
    if (!kind.link) return world.says(message);
    const bytes = message instanceof ArrayBuffer ? message.byteLength / (BEFORE ? 1 : 4) : 80;
    const { kbits, late, gaps } = kind.link;
    let at = Math.max(world.seconds, free) + bytes / ((kbits * 1000) / 8);
    while (gaps && at > gap) {
      const lasts = gaps.least + (gaps.most - gaps.least) * random();
      at += lasts;
      gap += lasts + gaps.every * (0.5 + random());
    }
    free = at;
    world.clock.set(() => world.says(message), (at + late - world.seconds) * 1000);
  };

  let pcm: ArrayBuffer[] = [];
  let played = false;
  let over = "";
  const stops: { at: number; left: number | null; seconds: number; file: string }[] = [];
  world.desk.hears = (message) => {
    if (message instanceof ArrayBuffer) return void pcm.push(message);
    if (message.type === "start") {
      sends({ type: "state", state: "listening" });
      sends({ type: "ready", seconds: 300, quote_seconds: 90, mode: "live", mic: true, closed: "", opens: "" });
    } else if (message.type === "ping") sends({ type: "pong" });
    else if (message.type === "played") played = true;
    else if (message.type === "speech_end") {
      const left = typeof message.left === "number" ? message.left : null;
      const file = `${kind.name.replace(/[^a-z0-9.-]+/gi, "-")}-${number}-${stops.length}`;
      if (pcm.length) writeFileSync(join(into, `${file}.pcm`), Buffer.concat(pcm.map((part) => Buffer.from(part))));
      stops.push({ at: world.seconds, left, seconds: pcm.length * 0.04, file });
      pcm = [];
      if (left !== null) world.clock.set(() => (sends({ type: "carry_on", nobody: true, yes: "" }), sends({ type: "state", state: "speaking" })), TO_WORDS * 1000);
      else sends({ type: "state", state: "listening" });
    }
  };
  const { startCall } = await world.open();
  const talk = startCall(new Proxy({}, { get: (_, what) => (what === "ended" ? (why: string) => (over = why) : () => undefined) }));
  for (let i = 0; i < 1.5 * (RATE / 128); i++) await world.step();

  const said: Said[] = [];
  for (let k = 0; k < 5 && !over; k++) {
    speaks = LINES[(number + k) % LINES.length];
    const { name, half } = speaks;
    const begun = world.seconds;
    const before = world.played.length;
    const stopsBefore = stops.length;
    played = false;
    sends({ type: "agent", text: name });
    sends({ type: "state", state: "speaking" });
    // A line that is being made comes about four times as fast as he says it.
    const size = kind.kept && BEFORE ? half.length : STREAMED;
    const every = kind.kept ? 0 : 60;
    for (let at = 0, piece = 0; at < half.length; at += size, piece++) world.clock.set(() => sends(half.slice(at, at + size).buffer), every * piece);
    world.clock.set(() => (sends({ type: "turn" }), sends({ type: "stage", stage: "" })), every * Math.ceil(half.length / size) + 1);
    while (!played && !over && world.seconds < begun + 90) await world.step();
    const one = whatWasHeard(name, half, world.played.slice(before), begun, world.seconds);
    one.stops = stops.length - stopsBefore;
    one.why = over ? `the page hung up: ${over}` : one.heard > 0.985 ? "" : "never finished";
    said.push(one);
    if (over) break;
    sends({ type: "state", state: "listening" });
    const until = world.seconds + 1 + random();
    while (world.seconds < until) await world.step();
  }
  if (!over) talk.end();
  return { kind: kind.name, number, said, stops, seconds: world.seconds };
}

const began = process.hrtime.bigint();
const all = CASES.filter(({ name }) => wanted.test(name)).flatMap((kind) => Array.from({ length: CALLS }, (_, number) => [kind, number] as const));
const results = [];
for (const [at, [kind, number]] of all.entries()) if (at % only[1] === only[0] - 1) results.push(await run(kind, number));
writeFileSync(join(into, `lines-${only[0]}.json`), JSON.stringify(results));
process.stdout.write(`${results.length} calls in ${(Number(process.hrtime.bigint() - began) / 1e9).toFixed(1)} s\n`);
process.exit(0);
