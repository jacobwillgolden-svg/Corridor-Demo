// From frontend/: npm test
// He finishes his lines: the page's own call code, in the made-up browser of evals/loud-room.
import assert from "node:assert/strict";
import { test } from "node:test";
import { World } from "../../evals/loud-room/browser.ts";
import { asText, inWords } from "../src/call/in-words.ts";
import { callRecord, deviceOf } from "../src/call-record.ts";
import { overHim } from "../src/listen/over.ts";
import { voiced } from "../src/listen/near.ts";
import { hisEcho } from "../src/over-him.ts";

const PAGE = new URL("..", import.meta.url).pathname;
const RATE = 48000;

/** Something with a pitch that comes and goes three times a second, as a voice does. */
const voice = (seconds: number, loud: number, rate: number, pitch = 140) =>
  Float32Array.from({ length: Math.round(seconds * rate) }, (_, i) => {
    const t = i / rate;
    const swell = Math.max(0.05, Math.sin(2 * Math.PI * 1.5 * t) ** 2);
    return loud * swell * [1, 2, 3, 5, 9].reduce((sum, k) => sum + Math.sin(2 * Math.PI * pitch * k * t) / k, 0) * 0.5;
  });
/** Air on the microphone. */
const breath = (seconds: number, loud: number) => {
  let seed = 5;
  return Float32Array.from({ length: Math.round(seconds * RATE) }, (_, i) => {
    seed = (Math.imul(seed, 1103515245) + 12345) & 0x7fffffff;
    return loud * (seed / 0x3fffffff - 1) * Math.sin((Math.PI * i) / (seconds * RATE));
  });
};

type Around = { sound?: Float32Array; at?: number; echo?: number; slips?: boolean; kbits?: number; whole?: boolean; busy?: boolean };

/** He says one line of eight seconds. Gives what the page sent, what it recorded, and when he was heard. */
async function oneLine({ sound, at = 4, echo = 0, slips = false, kbits = 0, whole = false, busy = false }: Around) {
  const world = new World(PAGE, {
    echo,
    echoLate: 0.05,
    fetches: 100, // Without the networks: they aren't there yet.
    busy: busy ? (seconds) => seconds > 2 && seconds % 1.7 < 0.4 : undefined,
    air(from, into) {
      const start = from - Math.round((at + 2) * RATE); // His line begins two seconds into the call.
      for (let i = 0; i < into.length; i++) into[i] = 0.0002 * Math.sin(i + from) + (sound?.[start + i] ?? 0);
      if (slips) world.room.echo = (from / RATE) % 2.5 < 0.35 ? 0.4 : 0.01;
    },
  });
  const sent: Record<string, unknown>[] = [];
  const line = voice(8, 0.25, 24000, 110);
  const pcm = Int16Array.from(line, (one) => one * 32767);
  let free = 0;
  const says = (message: Record<string, unknown> | ArrayBuffer) => {
    if (!kbits) return world.says(message);
    free = Math.max(free, world.seconds) + (message instanceof ArrayBuffer ? message.byteLength : 80) / (kbits * 125);
    world.clock.set(() => world.says(message), (free - world.seconds) * 1000);
  };
  world.desk.hears = (message) => {
    if (message instanceof ArrayBuffer) return;
    sent.push({ ...message, time: world.seconds });
    if (message.type === "start") {
      says({ type: "state", state: "listening" });
      says({ type: "ready", mode: "live", mic: true });
    } else if (message.type === "ping") says({ type: "pong", got: world.taken });
    else if (message.type === "speech_end") world.clock.set(() => says({ type: "carry_on", nobody: true, yes: "" }), 350);
  };
  const { startCall } = await world.open();
  const call = startCall(new Proxy({}, { get: () => () => undefined }));
  while (world.seconds < 2) await world.step();
  says({ type: "agent", text: "One line of his." });
  says({ type: "state", state: "speaking" });
  const size = whole ? pcm.length : 6000;
  for (let from = 0, k = 0; from < pcm.length; from += size, k++) world.clock.set(() => says(pcm.slice(from, from + size).buffer), 60 * k);
  world.clock.set(() => says({ type: "turn", n: 1 }), 60 * Math.ceil(pcm.length / size));
  while (world.seconds < 30 && !sent.some(({ type }) => type === "played")) await world.step();
  const spans = world.played.map(({ samples, rate, from, to }) => [from, Math.min(to, from + samples.length / rate)]).filter(([from, to]) => to > from).sort(([one], [other]) => one - other);
  const breaks = spans.slice(1).map(([from], i) => from - spans[i][1]).filter((gap) => gap > 0.005);
  call.end();
  return { sent, breaks, record: sent.find(({ type }) => type === "record") as Record<string, never> | undefined, begins: spans[0][0] - 2 };
}

test("nobody speaks, and he says all of it without a break", async () => {
  const { breaks, record, sent } = await oneLine({});
  assert.deepEqual(breaks, []);
  assert.equal(record?.end, "all");
  assert.equal(record?.heard, 8);
  assert.equal(sent.find(({ type }) => type === "played")?.n, 1, "which line it was");
});

for (const [what, around] of Object.entries({
  "a breath into the microphone": { sound: breath(0.9, 0.05) },
  "a loud one": { sound: breath(1.2, 0.3) },
  "his own voice, when the phone's echo canceller slips": { slips: true },
  "his own voice, all the time": { echo: 0.4 },
  "his own voice, on a page that is busy": { echo: 0.2, busy: true },
})) {
  test(`${what} doesn't stop him`, async () => {
    const { breaks, sent, record } = await oneLine(around);
    assert.deepEqual(breaks, [], JSON.stringify(record));
    assert.ok(!sent.some(({ type, aside }) => type === "speech_end" && !aside));
  });
}

test("a caller makes him quieter at once and stops him within seven tenths of a second", async () => {
  const { sent, record } = await oneLine({ sound: voice(1.5, 0.3, RATE, 210) });
  const end = sent.find(({ type }) => type === "speech_end")!;
  assert.ok(end && !end.aside && Number(end.left) > 2, JSON.stringify(sent));
  const [stop] = record!.stops as unknown as { was: string; at: number; took: number; then: string }[];
  assert.equal(stop.was, "caller");
  assert.ok(stop.at > 4 && stop.at < 4.8, `he had said ${stop.at} s`);
  assert.ok(stop.took <= 0.7, String(stop.took));
  assert.equal(stop.then, "went on", "the server said so");
});

test("one short word is written down while he goes on", async () => {
  const stop = Float32Array.from({ length: 0.34 * RATE }, (_, i) => 0.2 * (Math.sin((2 * Math.PI * 210 * i) / RATE) + 0.5 * Math.sin((2 * Math.PI * 420 * i) / RATE)));
  const { sent, breaks } = await oneLine({ sound: stop, at: 4.12 }); // While he is loud. In a pause of his nobody else can be meant, and he stops at once.
  const end = sent.find(({ type }) => type === "speech_end");
  assert.equal(end?.aside, true, JSON.stringify(sent));
  assert.deepEqual(breaks, []);
});

test("on a line that is too slow he waits a little more, instead of stuttering all along", async () => {
  const { breaks, record } = await oneLine({ kbits: 330 });
  assert.ok(breaks.length <= 6, `${breaks.length} breaks`);
  assert.equal(record?.holes, breaks.length);
  assert.equal(record?.end, "all");
});

test("he gets quieter first, and only what goes on then stops him", () => {
  const told: boolean[] = [];
  // x: louder than he can be, o: still there, and no louder than he is.
  const feed = (frames: string) => {
    const over = overHim((on) => told.push(on));
    return [...frames].map((one) => over.frame(one === "x", false, one === "o").is);
  };
  assert.ok(feed("x.x.x.x...").every((is) => is === "nobody"));
  assert.deepEqual(feed("xxxx" + ".....xxx").at(-1), "caller");
  assert.deepEqual(feed("xxxx" + ".............").at(-1), "scrap");
  assert.deepEqual(told, [true, false, true, false]);
  assert.deepEqual(feed("xxxx" + "ooooo.........xxx").at(-1), "caller", "\"no\", a pause, and \"wait\"");
  assert.equal(feed("xxxx" + "o".repeat(40)).indexOf("scrap"), 4 + 23, "after a second he goes on in any case");
  assert.ok(feed("xxxx" + "x...x...x....").every((is) => is !== "caller"), "one crack now and then is no voice");
});

test("what fades with him was his own voice, and what doesn't is somebody else's", () => {
  const says = (mic: (his: number) => number) => {
    const echo = hisEcho();
    for (let i = 0; i < 60; i++) echo.frame(0.01, 0.5, false);
    for (let i = 0; i < 4; i++) echo.frame(mic(0.5), 0.5, false);
    echo.suspect(true);
    let loud = 0;
    for (let i = 0; i < 9; i++) loud += Number(mic(0.1) > echo.frame(mic(0.1), 0.1, false));
    return loud;
  };
  assert.equal(says((his) => 0.6 * his), 0);
  assert.ok(says(() => 0.3) >= 3);
});

test("what stopped him once and was himself doesn't stop him there again", () => {
  // Without an echo canceller one loud word of his stopped him eleven times: he was told that it was he, and went on into the same word.
  const stops = (says: (echo: ReturnType<typeof hisEcho>) => void, mic: number) => {
    const echo = hisEcho();
    for (let i = 0; i < 60; i++) echo.frame(0.1, 0.5, false);
    for (let i = 0; i < 4; i++) echo.frame(0.4, 0.5, false);
    echo.suspect(true);
    for (let i = 0; i < 9; i++) echo.frame(0.4, 0.1, false); // The room holds the word for a moment, so it doesn't fade.
    const remains = echo.remains();
    echo.suspect(false, true);
    says(echo);
    for (let i = 0; i < 20; i++) echo.frame(0, 0, false);
    for (let i = 0; i < 20; i++) echo.frame(0.1, 0.5, false);
    return [remains, mic > echo.frame(mic, 0.5, false)];
  };
  assert.deepEqual(stops((echo) => echo.wrong(), 0.4), [true, false]);
  assert.deepEqual(stops((echo) => echo.right(), 0.4), [true, true], "somebody who has cut in once isn't taken for him the next time");
});

test("only what stays as loud as it was goes on after he got quieter", () => {
  const remains = (mic: (his: number) => number, voice = 0.5) => {
    const echo = hisEcho();
    for (let i = 0; i < 60; i++) echo.frame(0.05, 0.5, false);
    for (let i = 0; i < 10; i++) echo.frame(mic(voice), voice, false);
    echo.suspect(true);
    for (let i = 0; i < 12; i++) echo.frame(mic(voice / 5), voice / 5, false);
    return echo.remains();
  };
  assert.equal(remains((his) => 0.8 * his), false, "his own voice");
  assert.equal(remains((his) => 0.8 * his + 0.02), false, "in a room that isn't quite quiet");
  assert.equal(remains(() => 0.3), true, "a caller");
  assert.equal(remains((his) => 0.3 + 0.1 * his), true, "with some of him");
  assert.equal(remains(() => 0.3, 0), true, "while he takes a breath");
});

test("a voice has a pitch, and a breath has none", () => {
  const frames = (sound: Float32Array) => Array.from({ length: Math.floor(sound.length / 640) }, (_, i) => Int16Array.from(sound.subarray(i * 640, (i + 1) * 640), (one) => one * 32767));
  const share = (sound: Float32Array) => frames(sound).filter(voiced).length / frames(sound).length;
  assert.ok(share(voice(2, 0.2, 16000)) > 0.8);
  assert.ok(share(voice(2, 0.2, 16000, 230)) > 0.8);
  assert.ok(share(breath(2, 0.2)) < 0.05);
  assert.equal(voiced(new Int16Array(640)), false);
});

test("the record says in plain words what became of each line, and has no word of the call in it", () => {
  let time = 0;
  const done: unknown[] = [];
  const log = callRecord(() => time, (line) => done.push(line));
  log.begins(80, { count: 0, seconds: 0 });
  time = 0.6;
  log.came(9.4);
  log.stops({ was: "scrap", level: 0.2, limit: 0.04, his: 0.4, sure: -1, took: 0.5 }, 7);
  log.stops({ was: "caller", level: 0.31, limit: 0.04, his: 0.4, sure: 0.9, took: 0.6 }, 5.3);
  time = 2.1;
  log.wentOn();
  log.stops({ was: "caller", level: 0.31, limit: 0.04, his: 0.4, sure: 0.9, took: 0.6 }, 4.3);
  log.sound("interrupted");
  log.ends("cut", 4.3, { count: 1, seconds: 0.7 });
  log.begins(60, { count: 1, seconds: 0.7 });
  log.wrote(60);
  log.ends("all", 0, { count: 1, seconds: 0.7 });
  assert.equal(done.length, 2);
  const [line, next] = log.record.lines;
  assert.deepEqual([line.came, line.heard, line.waited, line.holes, line.end], [9.4, 5.1, 0.6, 1, "cut"]);
  assert.equal(
    inWords(line),
    "5.1 s of 9.4 s heard. The caller had the floor. A short sound over him after 2.4 s, and he went on (0.2 loud, over 0.04). " +
      "Somebody heard over him after 4.1 s (0.31 loud, over 0.04), and he went on 1.5 s later. " +
      "Somebody heard over him after 5.1 s (0.31 loud, over 0.04). A hole of 0.7 s: his voice came too slowly. The phone's sound was interrupted.",
  );
  assert.equal(inWords(next), "It had no voice and was only written.");
  assert.ok(asText({ ...log.record, device: "iPhone, iOS 18.6, Safari 18.6", mic: 48000 }).startsWith("iPhone, iOS 18.6, Safari 18.6. Microphone 48 kHz."));
});

test("which phone it was", () => {
  assert.equal(deviceOf("Mozilla/5.0 (iPhone; CPU iPhone OS 18_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/27.1 Mobile/15E148 Safari/604.1"), "iPhone, Safari 27.1");
  assert.equal(deviceOf("Mozilla/5.0 (iPhone; CPU iPhone OS 17_4_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4.1 Mobile/15E148 Safari/604.1"), "iPhone, iOS 17.4, Safari 17.4.1");
  assert.equal(deviceOf("Mozilla/5.0 (Linux; Android 15; Pixel 9) AppleWebKit/537.36 Chrome/140.0 Mobile Safari/537.36"), "Android 15");
});

test("the pieces of his voice are joined without a seam, at any rate of the speaker", async () => {
  const { seamless } = await import("../src/seamless.ts");
  const line = Int16Array.from({ length: 24000 }, (_, i) => 9000 * Math.sin((2 * Math.PI * 333 * i) / 24000));
  for (const rate of [48000, 44100, 24000, 16000]) {
    const [one, many] = [seamless(24000, rate), seamless(24000, rate)];
    const whole = one.next(line);
    const cuts = [0, 700, 6000, 6001, 6003, 12007, 24000];
    const parts = cuts.slice(1).flatMap((to, i) => [...many.next(line.subarray(cuts[i], to))]);
    const even = seamless(24000, rate); // As the server sends him: the steps between two samples don't add up to the last digit.
    for (let i = 0; i < 50; i++) assert.ok(even.next(line.subarray(0, 4800)).every(Number.isFinite), `at ${rate}`);
    assert.ok(Math.abs(parts.length - rate) <= 3 && Math.abs(parts.length - whole.length) <= 1, `${parts.length} at ${rate}`);
    assert.ok(parts.every((sample, i) => Math.abs(sample - (whole[i] ?? sample)) < 1e-6), "in pieces as in one");
    const late = 1 / 24000; // The curve needs one sample ahead.
    const apart = parts.map((sample, i) => Math.abs(sample - (9000 / 32768) * Math.sin(2 * Math.PI * 333 * (i / rate - 2 * late))));
    assert.ok(Math.max(...apart.slice(10)) < 0.002, String(Math.max(...apart.slice(10))));
  }
});
