import assert from "node:assert/strict";
import { test } from "node:test";
import { squeeze, unfold } from "../src/small-sound.ts";
import sample from "./small-sound.json" with { type: "json" };

const bytes = (text: string) => Uint8Array.from(Buffer.from(text, "base64"));
const pcm = new Int16Array(bytes(sample.pcm).buffer);

test("the page and the server make and read the same small sound", () => {
  // The same sample is in backend/tests/test_line.py.
  const made = squeeze(pcm, sample.step);
  assert.deepEqual(new Uint8Array(made.small), bytes(sample.small));
  assert.equal(made.at, sample.next);
  assert.deepEqual(new Uint8Array(unfold(bytes(sample.small).buffer).buffer), bytes(sample.back));
});

test("small sound is a quarter of the size, and what comes back is close to what went in", () => {
  const voice = Int16Array.from({ length: 4800 }, (_, i) => 8000 * Math.sin(i / 11) * Math.sin(i / 700));
  const back = unfold(squeeze(voice).small);
  assert.equal(squeeze(voice).small.byteLength, 4 + voice.byteLength / 4);
  const loud = voice.reduce((sum, one) => sum + one ** 2, 0), off = voice.reduce((sum, one, i) => sum + (one - back[i]) ** 2, 0);
  assert.ok(off / loud < 0.003, `${off / loud}`);
});

test("nothing, or less than a piece has, is no sound", () => {
  for (const size of [0, 1, 4]) assert.equal(unfold(new ArrayBuffer(size)).length, 0);
});
