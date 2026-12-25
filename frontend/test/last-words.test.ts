// From frontend/: npm test
// Who speaks into his last word, or right after it, or a second time: the page's own call code, in the made-up browser of evals/loud-room.
import assert from "node:assert/strict";
import { test } from "node:test";
import { World } from "../../evals/loud-room/browser.ts";

const PAGE = process.env.PAGE ?? new URL("..", import.meta.url).pathname; // Another folder tries another version of it.
const RATE = 48000;

/** Something with a pitch that comes and goes, as a voice does. */
const voice = (seconds: number, loud: number, rate: number, pitch = 140) =>
  Float32Array.from({ length: Math.round(seconds * rate) }, (_, i) => {
    const t = i / rate;
    const swell = Math.max(0.05, Math.sin(2 * Math.PI * 1.5 * t) ** 2);
    return loud * swell * [1, 2, 3, 5, 9].reduce((sum, k) => sum + Math.sin(2 * Math.PI * pitch * k * t) / k, 0) * 0.5;
  });
/** One word, as loud from its beginning to its end. */
const word = (seconds: number, loud = 0.2) =>
  Float32Array.from({ length: Math.round(seconds * RATE) }, (_, i) => loud * (Math.sin((2 * Math.PI * 210 * i) / RATE) + 0.5 * Math.sin((2 * Math.PI * 420 * i) / RATE)));

/** When it's said: so long before he has finished, into his line, or after it. */
type Says = { line: number; left?: number; into?: number; after?: number; sound: Float32Array };
type Sent = { type: string; time: number; heard: number; aside?: boolean; left?: number; text?: string };

/** He says lines of so many seconds, one after the other. `answer`: what the server says to words over him. */
async function call({ lines, says, hello = 1, far = 0, answer = { type: "flush" } }: { lines: number[]; says: Says[]; hello?: number; far?: number; answer?: Record<string, unknown> }) {
  const sounds: { from: number; sound: Float32Array }[] = [];
  const world = new World(PAGE, {
    echo: 0.01,
    echoLate: 0.05,
    fetches: 100, // Without the networks. A tone is no voice to them.
    air(at, into) {
      for (let i = 0; i < into.length; i++) into[i] = 0.0002 * Math.sin(i + at);
      for (const { from, sound } of sounds) for (let i = Math.max(0, from - at); i < into.length && at + i - from < sound.length; i++) into[i] += sound[at + i - from];
    },
  });
  const sent: Sent[] = [];
  let heard = 0; // Seconds of the caller that came since the last end of speech.
  let [now, began, ended] = [0, Infinity, Infinity];
  const tell = (message: Record<string, unknown> | ArrayBuffer, ms = 0) => world.clock.set(() => world.says(message), ms + 1000 * far);
  const next = () => {
    if (++now > lines.length) return;
    const pcm = Int16Array.from(voice(lines[now - 1], 0.25, 24000, 110), (one) => one * 32767);
    [began, ended] = [Infinity, Infinity];
    const before = world.played.length;
    tell({ type: "agent", text: "One line of his." });
    tell({ type: "state", state: "speaking" });
    for (let from = 0, k = 0; from < pcm.length; from += 6000, k++) tell(pcm.slice(from, from + 6000).buffer, 10 * k);
    tell({ type: "turn", n: now }, 10 * Math.ceil(pcm.length / 6000));
    const look = () => (world.played.length > before ? (began = world.played[before].from) : world.clock.set(look, 5));
    look();
  };
  const over = () => {
    ended = world.seconds;
    world.clock.set(() => tell({ type: "state", state: "listening" }), 1000 * far);
    world.clock.set(next, 1800);
  };
  world.desk.hears = (message) => {
    if (message instanceof ArrayBuffer) return void (heard += message.byteLength / 32000);
    sent.push({ ...(message as Sent), time: world.seconds, heard });
    if (message.type === "start") {
      tell({ type: "state", state: "listening" });
      tell({ type: "ready", mode: "live", mic: true });
      world.clock.set(next, hello * 1000);
    } else if (message.type === "ping") tell({ type: "pong", got: world.taken });
    else if (message.type === "played") over();
    else if (message.type === "speech_end") {
      heard = 0;
      if (message.left === undefined) return;
      tell(message.aside ? { type: "carry_on", nobody: false, yes: "" } : answer, 350);
      if (!message.aside && answer.type === "flush") world.clock.set(over, 350);
    }
  };
  const { startCall } = await world.open();
  const talk = startCall(new Proxy({}, { get: () => () => undefined }));
  const left = [...says];
  const at: number[] = [];
  while (world.seconds < 60 && (left.length || world.seconds < Math.max(...at) + 6)) {
    await world.step();
    for (const one of [...left]) {
      if (one.line !== now) continue;
      const until = Math.max(...world.played.filter(({ to }) => to === Infinity).map(({ from, samples, rate }) => from + samples.length / rate)); // As it stands. After a pause it's later.
      const due = one.into !== undefined ? began + one.into : one.left !== undefined ? until - one.left : ended + one.after!;
      if (world.seconds < due) continue;
      if (one.left !== undefined && (world.seconds < began + 1 || (left.length < says.length && world.seconds < (sent.findLast(({ type }) => type === "speech_end")?.time ?? Infinity) + 0.5))) continue;
      left.splice(left.indexOf(one), 1);
      sounds.push({ from: world.at + 128, sound: one.sound });
      at.push(world.seconds);
    }
  }
  talk.end();
  return { sent, at, ends: sent.filter(({ type }) => type === "speech_end") };
}

for (const left of [0.5, 0.4, 0.3, 0.2, 0.1, 0]) {
  test(`a short word ${left} s before the end of his line is sent, and all of a longer one`, async () => {
    // "Don't send it." came through as "send it.", since what they began with was dropped when he had finished.
    const short = await call({ lines: [4.35], says: [{ line: 1, left, sound: word(0.4) }] });
    assert.ok(short.ends.length && short.ends[0].heard >= 0.35, JSON.stringify(short.ends));
    const long = await call({ lines: [4.35], says: [{ line: 1, left, sound: word(1.2) }] });
    assert.ok(long.ends.length === 1 && long.ends[0].heard >= 1.15 && !long.ends[0].aside, JSON.stringify(long.ends));
    assert.ok(long.ends[0].left !== undefined, "his own last word can be in it");
  });
}

test("on a line that is slow to say so, it's their turn once he has been heard", async () => {
  const { ends } = await call({ lines: [4], far: 0.3, says: [{ line: 1, after: 0.1, sound: word(0.4) }] });
  assert.ok(ends.length === 1 && ends[0].heard >= 0.35 && !ends[0].aside, JSON.stringify(ends));
});

for (const into of [1.5, 2, 3]) {
  test(`somebody who has cut in once can do it again, ${into} s into his next line`, async () => {
    const { ends, at } = await call({ lines: [8, 8], says: [{ line: 1, into: 3.16, sound: voice(2, 0.3, RATE, 210) }, { line: 2, into, sound: voice(2, 0.3, RATE, 210) }] });
    const second = ends.filter(({ time }) => time > at[1]);
    assert.ok(second.length && second.reduce((sum, { heard }) => sum + heard, 0) > 1.7, `of 2 s the page sent ${JSON.stringify(second)}`);
  });
}

// Not in his first second, which is only listened to.
for (const into of [1.33, 1.67, 2, 2.33, 2.67, 3]) {
  test(`what is said ${into} s into his line isn't torn in two`, async () => {
    const { ends } = await call({ lines: [9], says: [{ line: 1, into, sound: word(2, 0.3) }] });
    assert.ok(ends.length === 1 && !ends[0].aside && ends[0].heard > 1.95, JSON.stringify(ends));
  });
}

for (const after of [0.05, 0.2, 0.35]) {
  test(`he says hello at once, and who answers ${after} s later is heard`, async () => {
    const { ends } = await call({ lines: [3], hello: 0.02, says: [{ line: 1, after, sound: voice(3, 0.3, RATE, 210) }] });
    assert.ok(ends.length === 1 && ends[0].heard > 2.8, `of 3 s the page sent ${JSON.stringify(ends)}`);
  });
}

for (const left of [0.5, 0.4, 0.3, 0.1]) {
  test(`a yes over his last words isn't passed on while they say "No, wait." ${left} s before he has finished`, async () => {
    const { sent, at } = await call({ lines: [6], answer: { type: "carry_on", nobody: false, yes: "Yes, send it." }, says: [{ line: 1, left: 1.9, sound: word(0.9) }, { line: 1, left, sound: word(0.8) }] });
    const yes = sent.find(({ type }) => type === "text");
    assert.ok(!yes || yes.time < at[1] || yes.time > at[1] + 0.8, `the yes went out at ${yes?.time.toFixed(2)}, and they spoke from ${at[1].toFixed(2)}`);
  });
}

test("a yes over his last words is passed on when nothing comes after it", async () => {
  const { sent } = await call({ lines: [6], answer: { type: "carry_on", nobody: false, yes: "Yes, send it." }, says: [{ line: 1, left: 1.9, sound: word(0.9) }] });
  const played = sent.findIndex(({ type }) => type === "played");
  assert.ok(played >= 0 && sent.findIndex(({ type }) => type === "text") > played, JSON.stringify(sent.map(({ type }) => type)));
});
