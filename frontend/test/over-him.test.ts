// From frontend/: npm test
import assert from "node:assert/strict";
import { test } from "node:test";
import { phraseStart } from "../src/audio.ts";
import { hisEcho } from "../src/over-him.ts";

const FLOOR = 0.035;

/** A voice goes up and down a few times a second. */
const speech = (frame: number, loud: number) => loud * (0.35 + 0.65 * Math.abs(Math.sin(frame * 0.9)));

/** Runs 40 ms frames and says in which the microphone was somebody else's, with `share` of his voice coming back 3 frames late. */
function run(echo: ReturnType<typeof hisEcho>, frames: number, share: number, caller: (frame: number) => number = () => 0, loud = 0.6) {
  const his: number[] = [];
  const found: number[] = [];
  for (let frame = 0; frame < frames; frame++) {
    const voice = speech(frame, loud);
    his.push(voice);
    const mic = Math.hypot(share * (his[frame - 3] ?? 0), caller(frame), 0.01);
    if (mic > Math.max(FLOOR, echo.frame(mic, voice, false))) found.push(frame);
  }
  return found;
}

for (const [where, share] of [["headphones", 0], ["a laptop", 0.15], ["a phone", 0.8], ["a loud phone", 1.6]] as const) {
  test(`his own voice from ${where} never stops him`, () => {
    assert.deepEqual(run(hisEcho(), 500, share), []);
  });
}

for (const [where, share] of [["headphones", 0], ["a laptop", 0.15], ["a phone", 0.6]] as const) {
  test(`a caller over him on ${where} is heard within a fifth of a second`, () => {
    const echo = hisEcho();
    run(echo, 100, share);
    const found = run(echo, 30, share, (frame) => (frame >= 5 ? 1.2 : 0));
    assert.ok(found.filter((frame) => frame < 10).length >= 4, String(found));
  });
}

test("turned up in the middle, he learns from the first mistake", () => {
  const echo = hisEcho();
  run(echo, 100, 0.3);
  const first = run(echo, 12, 1.2);
  assert.ok(first.length > 0);
  echo.wrong();
  assert.deepEqual(run(echo, 200, 1.2), []);
});

test("after a slammed door a caller is heard again a few seconds later", () => {
  const echo = hisEcho();
  run(echo, 100, 0.1);
  run(echo, 4, 0.1, () => 3);
  echo.wrong();
  run(echo, 250, 0.1);
  assert.ok(run(echo, 20, 0.1, () => 0.8).length > 8);
});

test("when he is quiet only the room counts", () => {
  const echo = hisEcho();
  run(echo, 60, 0.8);
  for (let i = 0; i < 8; i++) echo.frame(0, 0, false);
  assert.equal(echo.frame(0.1, 0, false), 0);
  assert.equal(echo.lingers(), false);
});

test("a caller's own voice isn't learned as his, so the next word is heard too", () => {
  const echo = hisEcho();
  run(echo, 100, 0.2);
  for (let i = 0; i < 4; i++) run(echo, 3, 0.2, () => 1); // "Yes", "yes": each too short to stop him.
  run(echo, 25, 0.2);
  assert.ok(run(echo, 10, 0.2, () => 0.7).length > 5);
});

test("a speaker that is late over Bluetooth is still him", () => {
  const echo = hisEcho(() => 0.3);
  run(echo, 60, 0.8);
  for (let i = 0; i < 12; i++) echo.frame(0, 0, false);
  assert.equal(echo.lingers(), true);
  for (let i = 0; i < 4; i++) echo.frame(0, 0, false);
  assert.equal(echo.lingers(), false);
});

test("he goes on from the pause before the words he was in", () => {
  const rate = 1000;
  const samples = new Int16Array(3000).fill(5000);
  samples.fill(0, 1500, 1600);
  const start = phraseStart(samples, 2000, rate);
  assert.ok(start >= 1500 && start < 1600, String(start));
  assert.ok(phraseStart(samples, 2900, rate) >= 1900, "never more than a second back");
  assert.equal(phraseStart(samples, 0, rate), 0);
});
