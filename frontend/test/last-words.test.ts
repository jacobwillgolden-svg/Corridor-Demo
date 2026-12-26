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
type Says = { line: number; left?: number; into?: number; after?: number; sound?: Float32Array; taps?: string; tells?: Record<string, unknown> };
type Sent = { type: string; time: number; heard: number; aside?: boolean; left?: number; text?: string; k?: number; kept?: boolean };
type Answer = Record<string, unknown> & { ms?: number };

/** He says lines of so many seconds, one after the other. `answer`: what the server says to words over him, and to a
 * short one if it's a list: one answer for each sound. `later`: the same to one after him, or none. `late`: how far his voice comes behind, as over
 * Bluetooth. `echo`: how much of him is in the microphone. */
async function call({ lines, says, hello = 1, far = 0, late = 0, echo = 0.01, answer = { type: "flush" }, later }: { lines: number[]; says: Says[]; hello?: number; far?: number; late?: number; echo?: number; answer?: Answer | Answer[]; later?: Answer }) {
  const sounds: { from: number; sound: Float32Array }[] = [];
  const world = new World(PAGE, {
    echo,
    echoLate: 0.05 + late,
    late,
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
    if (message instanceof ArrayBuffer) return void (heard += 0.04); // One frame, however it's packed.
    sent.push({ ...(message as Sent), time: world.seconds, heard });
    if (message.type === "start") {
      tell({ type: "state", state: "listening" });
      tell({ type: "ready", mode: "live", mic: true });
      world.clock.set(next, hello * 1000);
    } else if (message.type === "ping") tell({ type: "pong", got: world.taken });
    else if (message.type === "played") over();
    else if (message.type === "speech_end") {
      heard = 0;
      if (message.left === undefined) return void (later && tell(later, 500));
      const { ms = 350, ...says } = (Array.isArray(answer) ? answer.shift() : message.aside ? null : answer) ?? { type: "carry_on", nobody: false, yes: "" };
      tell({ ...says, k: message.k }, ms);
      if (says.type === "flush") world.clock.set(over, ms);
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
      if (one.left !== undefined && (world.seconds < began + 1 || (sounds.length && world.seconds < (sent.findLast(({ type }) => type === "speech_end")?.time ?? Infinity) + 0.5))) continue;
      left.splice(left.indexOf(one), 1);
      if (one.taps) talk.sendText(one.taps);
      if (one.tells) tell(one.tells);
      if (one.sound) sounds.push({ from: world.at + 128, sound: one.sound });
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

for (const into of [1.4, 1.8, 2.2, 2.6, 3]) {
  test(`nor is "Make it - three hundred dollars", with a soft "it", ${into} s into it`, async () => {
    const sound = Float32Array.from([...word(0.3, 0.3), ...word(0.35, 0.06), ...word(0.1, 0.002), ...word(1.2, 0.3)]);
    const { ends } = await call({ lines: [9], says: [{ line: 1, into, sound }] });
    assert.ok(ends.length === 1 && !ends[0].aside && ends[0].heard > 1.85, JSON.stringify(ends));
  });
}

for (const ms of [900, 1500]) {
  test(`"that was nobody", said ${ms} ms late about a short sound, isn't said of the sentence after it`, async () => {
    // It was taken for how loud he can be, and nobody could cut in on his next line.
    const sentence = voice(2, 0.3, RATE, 210);
    const says = [{ line: 1, into: 2.16, sound: word(0.4) }, { line: 1, into: 3.36, sound: sentence }, { line: 2, into: 2, sound: sentence }];
    const { ends, at } = await call({ lines: [9, 9], says, answer: [{ type: "carry_on", nobody: true, yes: "", ms }, { type: "flush" }, { type: "flush" }] });
    const next = ends.filter(({ time }) => time > at[2]);
    assert.ok(next.reduce((sum, { heard }) => sum + heard, 0) > 1.7, `of 2 s the page sent ${JSON.stringify(next)}`);
  });
}

for (const [gap, into] of [[0.2, 1.67], [0.3, 2], [0.45, 2.33], [0.45, 3]]) {
  test(`"No", ${gap} s of nothing, and "wait" arrive together`, async () => {
    const sound = Float32Array.from([...word(0.3), ...new Float32Array(gap * RATE), ...word(0.4)]);
    const { ends } = await call({ lines: [9], says: [{ line: 1, into, sound }] });
    const last = ends.at(-1)!;
    assert.ok(!last.aside && last.heard > gap + 0.65 && last.left !== undefined, JSON.stringify(ends));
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

for (const left of [0.6, 0.45, 0.3, 0.15]) {
  test(`after a yes over his last words a cough ${left} s before he has finished doesn't lose it, and a "no" does`, async () => {
    const says = [{ line: 1, left: 1.9, sound: word(0.7) }, { line: 1, left, sound: word(0.3) }];
    const yes = { type: "carry_on", nobody: false, yes: "Yes, send it." };
    const passedOn = async (then: Record<string, unknown>) => (await call({ lines: [6], says: [...says], answer: [yes, then] })).sent.filter(({ type }) => type === "text").length;
    assert.equal(await passedOn({ type: "carry_on", nobody: true, yes: "" }), 1);
    assert.equal(await passedOn({ type: "flush" }), 0);
  });
}

const yeses = ({ sent }: { sent: Sent[] }) => sent.filter(({ type }) => type === "text");

/** "Stop.": there's hardly a pitch in it. */
const stop = (() => {
  let at = 1;
  const hiss = (seconds: number) => Float32Array.from({ length: Math.round(seconds * RATE) }, () => 0.25 * (((at = (at * 48271) % 2147483647) / 2147483647) * 2 - 1));
  return Float32Array.from([...hiss(0.16), ...word(0.04, 0.3), ...hiss(0.12)]);
})();
for (const left of [0.9, 0.6, 0.3]) {
  test(`after a yes over his last words "Stop." ${left} s before he has finished isn't taken for a breath`, async () => {
    // As long as the networks aren't there, a short sound without a pitch is one, and he goes on over it.
    const says = [{ line: 1, left: 1.9, sound: word(0.7) }, { line: 1, left, sound: stop }];
    const { sent, ends } = await call({ lines: [6], echo: 0, says, answer: [{ type: "carry_on", nobody: false, yes: "Yes, send it." }, { type: "flush" }] });
    assert.ok(ends.length === 2 && !yeses({ sent }).length, JSON.stringify([ends, yeses({ sent })]));
  });
}

const TAP = { line: 1, into: 1.5, taps: "Yes, send it." };
for (const when of [{ left: 0.5 }, { left: 0.3 }, { left: 0.1 }, { left: 0.02 }, { after: 0 }, { after: 0.1 }, { after: 0.3 }]) {
  test(`a tap on "Yes, send it" while he reads doesn't count if they say "No, wait.", ${JSON.stringify(when)}`, async () => {
    // It went out in the moment he had finished, and the money with it, before their first word had come through.
    assert.deepEqual(yeses(await call({ lines: [6], says: [TAP, { line: 1, ...when, sound: word(0.9) }] })), []);
  });
}

test("a tap while he reads is passed on when he has finished and nobody speaks, and also after a cough", async () => {
  const quiet = await call({ lines: [6], says: [TAP] });
  const played = quiet.sent.find(({ type }) => type === "played")!;
  assert.ok(yeses(quiet).length === 1 && yeses(quiet)[0].time >= played.time && yeses(quiet)[0].time < played.time + 0.8, JSON.stringify(yeses(quiet)));
  assert.equal(yeses(await call({ lines: [6], answer: [{ type: "carry_on", nobody: true, yes: "" }], says: [TAP, { line: 1, left: 0.3, sound: word(0.25) }] })).length, 1);
});

test("so is any other clear yes that is typed while he reads", async () => {
  for (const taps of ["That's right.", "Yes, sell it.", "Of course", "Please do.", "I agree"]) {
    const { sent } = await call({ lines: [6], says: [{ ...TAP, taps }] });
    assert.ok(yeses({ sent }).length === 1 && yeses({ sent })[0].time > sent.find(({ type }) => type === "played")!.time, taps);
  }
  const { sent } = await call({ lines: [6], says: [{ ...TAP, taps: "Yes, but make it 300" }] });
  assert.ok(sent.findIndex(({ type }) => type === "barge_in") >= 0, "and anything else cuts in");
});

test("a sound over him says that a tap waits, so that a short \"What?\" can take it back", async () => {
  const kept = async (says: Says[]) => (await call({ lines: [6], says: [...says, { line: 1, left: 1, sound: word(0.3) }] })).ends.map((end) => end.kept ?? false);
  assert.deepEqual([await kept([TAP]), await kept([])], [[true], [false]]);
});

test("a short word over him, and he is told to forget the tap: it isn't passed on, and he is asked again by voice", async () => {
  const said = await call({ lines: [6], answer: [{ type: "carry_on", nobody: false, yes: "", forget: true }], says: [TAP, { line: 1, left: 1, sound: word(0.3) }] });
  assert.ok(said.ends.length === 1 && !yeses(said).length && said.sent.some(({ type }) => type === "played"), JSON.stringify(said.sent));
});

for (const left of [4, 2.5]) {
  test(`a tap outlives an answer that takes seven seconds, about a cough ${left} s before he has finished`, async () => {
    const says = [TAP, { line: 1, left, sound: word(0.25) }, { line: 1, after: 6, tells: { type: "pong" } }];
    const slow = await call({ lines: [12], answer: [{ type: "carry_on", nobody: true, yes: "", ms: 7000 }], says });
    assert.equal(yeses(slow).length, 1, JSON.stringify(slow.sent));
  });
}

const NOISE = { type: "state", state: "listening" };
for (const after of [0.2, 0.3, 0.4]) {
  test(`a tap while he reads outlives a cough ${after} s after him`, async () => {
    assert.equal(yeses(await call({ lines: [6], later: NOISE, answer: [{ type: "carry_on", nobody: true, yes: "" }], says: [TAP, { line: 1, after, sound: word(0.25) }] })).length, 1);
  });
}

test("a tap while he reads outlives a drum that begins after him and goes on and on", async () => {
  const beats = Float32Array.from({ length: 9 * RATE }, (_, i) => (i % Math.round(0.45 * RATE) < 0.05 * RATE ? 0.3 * Math.sin((2 * Math.PI * 180 * i) / RATE) : 0));
  const { sent } = await call({ lines: [6], later: NOISE, answer: { type: "carry_on", nobody: true, yes: "" }, says: [TAP, { line: 1, after: 0.05, sound: beats }] });
  assert.ok(yeses({ sent }).length === 1 && yeses({ sent })[0].time < sent.find(({ type }) => type === "played")!.time + 3, JSON.stringify(yeses({ sent })));
});

test('an "um" over his question, answered late, doesn\'t hold up a tap over his next line', async () => {
  const says = [{ line: 1, left: 1, sound: word(0.25) }, { line: 1, after: 0.3, sound: word(1) }, { line: 2, into: 3, taps: "Yes, send it." }];
  assert.equal(yeses(await call({ lines: [4, 6], later: { type: "you", text: "Send it to Maria." }, answer: [{ type: "carry_on", nobody: true, yes: "", ms: 1100 }], says })).length, 1);
});

test("a tap is given up when the microphone goes away in the middle of a word", async () => {
  const says = [TAP, { line: 1, after: 0.1, sound: word(3) }, { line: 1, after: 0.6, tells: { type: "mode", mode: "backup" } }];
  assert.deepEqual(yeses(await call({ lines: [6], says })), []);
});

test("a noise of nine seconds that begins as he finishes holds a tap up, and doesn't lose it", async () => {
  const says = [TAP, { line: 1, after: 0.05, sound: voice(9, 0.3, RATE, 210) }, { line: 1, after: 8, tells: { type: "pong" } }]; // And six seconds more.
  const noise = await call({ lines: [6], answer: { type: "carry_on", nobody: true, yes: "" }, says });
  assert.ok(yeses(noise).length === 1 && yeses(noise)[0].time > noise.at[1] + 9, JSON.stringify(yeses(noise)));
  assert.deepEqual(yeses(await call({ lines: [6], answer: { type: "flush" }, says })), [], "and words take it back");
});

test("a tap while he reads is given up when somebody goes on speaking after him, whatever that is", async () => {
  assert.deepEqual(yeses(await call({ lines: [6], says: [TAP, { line: 1, after: 0.05, sound: voice(14, 0.3, RATE, 210) }] })), []);
});
