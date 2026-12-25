/** Runs made-up calls through the page's own call code, and writes down what it made of them.
 *
 *     node evals/loud-room/calls.ts <folder with calls.json> <folder for the results> [<the page's folder>]
 *
 * The caller answers once the clerk has asked, or talks over him, with the room's noise all the while. The desk answers as
 * our server does (backend/app/session.py), but knows who spoke: whether the words are right is for score.py. */
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { PAGE, RATE, World } from "./browser.ts";

type Line = { kind: string; name: string; parts: { file: string; after: number }[] };
type Exchange = { clerk: string; line: Line; wait: number; over?: number };
type Call = {
  id: string; voice: string; room: string; strength: number | null; device: string;
  loud: number; noise: string | null; noiseFrom: number; noiseLoud: number; echo: number; echoLate: number; late: number; gain?: boolean;
  exchanges: Exchange[];
};

const [from, into, page = PAGE] = process.argv.slice(2).map((path) => resolve(path));
const only = process.env.PART ? process.env.PART.split("/").map(Number) : [1, 1]; // "2/4": every fourth call, from the second.
const calls = (JSON.parse(readFileSync(join(from, "calls.json"), "utf8")) as Call[]).filter((_, at) => at % only[1] === only[0] - 1);
mkdirSync(into, { recursive: true });

const files = new Map<string, Float32Array>();
/** 48 kHz floats, as make_calls.py writes them. */
function sound(file: string): Float32Array {
  let found = files.get(file);
  if (!found) {
    const bytes = readFileSync(join(from, file));
    found = new Float32Array(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.length));
    if (files.size > 400) files.clear();
    files.set(file, found);
  }
  return found;
}

/** The same dice every time, so that two versions of the page hear the same calls. */
function dice(seed: number) {
  return () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const REPLY_AFTER = 1.2; // Seconds: speech to text, and the model.
const TO_WORDS = 0.35;
const GIVES_UP = 21; // The page ends every line after 18 seconds at the latest.
const LONGEST = 240;

/** A phone turns a quiet microphone up and a loud one down, over a second or two, and the room with it. */
function gainControl() {
  let gain = 1;
  let loud = 0;
  return (into: Float32Array) => {
    let sum = 0;
    for (const sample of into) sum += sample * sample;
    loud += (Math.sqrt(sum / into.length) - loud) * 0.004;
    const wanted = Math.min(20, 0.09 / Math.max(0.0005, loud));
    gain += (wanted - gain) * (wanted < gain ? 0.01 : 0.0015);
    for (let i = 0; i < into.length; i++) into[i] *= gain;
  };
}

async function run(call: Call) {
  const noise = call.noise ? sound(call.noise) : null;
  const saying: { samples: Float32Array; at: number }[] = []; // At which sample of the call each part of a line begins.
  const adjust = call.gain ? gainControl() : null;
  const random = dice(call.noiseFrom);
  const world = new World(page, {
    echo: call.echo,
    echoLate: call.echoLate,
    late: call.late,
    air(at, into) {
      into.fill(0);
      if (noise) for (let i = 0; i < into.length; i++) into[i] = noise[(call.noiseFrom + at + i) % noise.length] * call.noiseLoud;
      for (let i = 0; i < into.length; i++) into[i] += 0.0003 * (random() - 0.5); // No microphone is silent.
      for (const { samples, at: start } of saying) {
        const first = at - start;
        if (first <= -into.length || first >= samples.length) continue;
        for (let i = Math.max(0, -first); i < into.length && first + i < samples.length; i++) into[i] += samples[first + i] * call.loud;
      }
    },
  });
  if (adjust) {
    const air = world.room.air;
    world.room.air = (at, into) => (air(at, into), adjust(into));
  }

  const turns: Record<string, unknown>[] = [];
  const lines: Record<string, unknown>[] = [];
  let pcm: ArrayBuffer[] = [];
  let firstAt = 0;
  let lastAt = 0;
  let answered = 0; // Turns of the caller that the desk has replied to.
  let speaking = false;
  let muted = false;
  let misheard = false;
  let readBack = false;
  let playedAt = -1;
  let queue: number[] = [];
  let now: { from: number; to: number } | null = null; // The line that is being said, or was last.

  const later = (seconds: number, act: () => void) => queue.push(world.clock.set(act, seconds * 1000));
  const says = (message: Record<string, unknown>) => world.says(message);
  const quiet = () => {
    queue.forEach(world.clock.clear);
    queue = [];
  };

  function say(name: string) {
    muted = false;
    playedAt = -1;
    readBack = false;
    const samples = sound(`clerk/${name}.f32`);
    says({ type: "agent", text: name });
    says({ type: "state", state: "speaking" });
    speaking = true;
    // 24 kHz, a quarter of a second at a time, faster than he speaks.
    const half = new Int16Array(samples.length >> 1);
    for (let i = 0; i < half.length; i++) half[i] = Math.max(-1, Math.min(1, (samples[2 * i] + samples[2 * i + 1]) / 2)) * 32767;
    let piece = 0;
    for (let at = 0; at < half.length; at += 6000) later(0.06 * piece++, () => muted || world.says(half.slice(at, at + 6000).buffer));
    later(0.06 * piece, () => {
      says({ type: "turn" });
      says({ type: "stage", stage: "" });
    });
  }

  function endOfSpeech(message: Record<string, unknown>) {
    const left = typeof message.left === "number" ? message.left : null;
    const bytes = pcm.reduce((sum, part) => sum + part.byteLength, 0);
    const taken = pcm;
    pcm = [];
    const to = lastAt;
    const start = to - bytes / 32000;
    const his = now && Math.min(to, now.to) - Math.max(start, now.from) > 0.15; // Somebody who only hears a cough says so.
    const over = left !== null;
    const name = `${call.id}-${turns.length}`;
    if (bytes >= 3200) writeFileSync(join(into, `${name}.pcm`), Buffer.concat(taken.map((part) => Buffer.from(part))));
    turns.push({ name, from: start, to, begun: firstAt, ended: world.seconds, seconds: bytes / 32000, left, his, message });
    if (bytes < 3200) return over ? carryOn() : says({ type: "state", state: "listening" });
    says({ type: "state", state: "thinking" });
    later(TO_WORDS, () => {
      if (over && !his) return carryOn();
      if (over) bargeIn();
      if (!his) {
        if (misheard || readBack || speaking) return speaking || says({ type: "state", state: "listening" });
        misheard = true;
        return say("misheard");
      }
      misheard = false;
      answered += 1;
      says({ type: "you", text: "..." });
      says({ type: "state", state: "thinking" });
    });
  }

  function carryOn() {
    says({ type: "carry_on", nobody: true, yes: "" });
    says({ type: "state", state: speaking ? "speaking" : "listening" });
  }

  function bargeIn() {
    muted = true;
    speaking = false;
    quiet();
    playedAt = world.seconds;
    says({ type: "flush" });
    says({ type: "state", state: "listening" });
  }

  world.desk.hears = (message) => {
    if (message instanceof ArrayBuffer) {
      if (!pcm.length) firstAt = world.seconds;
      lastAt = world.seconds;
      pcm.push(message);
      return says({ type: "state", state: "hearing" });
    }
    if (message.type === "start") {
      says({ type: "state", state: "listening" });
      says({ type: "ready", seconds: 300, quote_seconds: 90, mode: "live", mic: true, closed: "", opens: "" });
    } else if (message.type === "ping") says({ type: "pong", got: world.taken });
    else if (message.type === "played") {
      if (!speaking) return;
      speaking = false;
      playedAt = world.seconds;
      says({ type: "state", state: "listening" });
    } else if (message.type === "barge_in") bargeIn();
    else if (message.type === "speech_end") endOfSpeech(message);
  };

  const { startCall } = await world.open();
  const nothing = new Proxy({}, { get: () => () => undefined });
  const talk = startCall(nothing);

  for (let i = 0; i < 1.5 * (RATE / 128); i++) await world.step(); // The microphone is asked for, and the call set up.
  for (const [at, exchange] of call.exchanges.entries()) {
    const replies = answered;
    say(exchange.clerk);
    readBack = false;
    // He has asked, or is cut off in the middle.
    const asked = world.seconds;
    while (exchange.over === undefined ? playedAt < 0 : world.seconds < asked + exchange.over) {
      if (world.seconds > asked + 40) break; // A line that never ends. It counts against the page below.
      await world.step();
    }
    if (exchange.clerk === "yes" || exchange.clerk === "no") readBack = true;
    let start = world.seconds + (exchange.over === undefined ? exchange.wait : 0);
    while (world.seconds < start) {
      if (exchange.over === undefined && speaking) start = world.seconds + 0.4; // He is asking what it was. The caller lets him finish.
      if (world.seconds > asked + 60) break;
      await world.step();
    }
    let begins = world.at + 128;
    const from = begins / RATE;
    let to = from;
    for (const { file, after } of exchange.line.parts) {
      const samples = sound(file);
      begins += Math.round(after * RATE);
      saying.push({ samples, at: begins });
      begins += samples.length;
      to = begins / RATE;
    }
    now = { from, to };
    const before = turns.length;
    while (world.seconds < to + GIVES_UP && !(world.seconds > to && turns.slice(before).some((turn) => turn.his && (turn.ended as number) > to - 0.2))) await world.step();
    lines.push({ name: exchange.line.name, kind: exchange.line.kind, over: exchange.over !== undefined, from, to, asked, heldUp: playedAt > 0 ? playedAt - asked : null, clerk: sound(`clerk/${exchange.clerk}.f32`).length / RATE, turns: [before, turns.length] });
    const until = world.seconds + REPLY_AFTER;
    while (world.seconds < until || (answered === replies && world.seconds < until + 0.5)) await world.step();
    if (world.seconds > LONGEST || at === call.exchanges.length - 1) break;
  }
  talk.end();
  quiet();
  return { id: call.id, voice: call.voice, room: call.room, strength: call.strength, device: call.device, seconds: world.seconds, lines, turns };
}

const began = process.hrtime.bigint();
const results = [];
for (const call of calls) results.push(await run(call));
writeFileSync(join(into, `results-${only[0]}.json`), JSON.stringify(results));
const seconds = results.reduce((sum, one) => sum + one.seconds, 0);
const took = Number(process.hrtime.bigint() - began) / 1e9;
process.stdout.write(`${results.length} calls, ${Math.round(seconds)} s of talk, in ${took.toFixed(1)} s\n`);
process.exit(0);
