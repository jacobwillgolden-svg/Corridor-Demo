import assert from "node:assert/strict";
import { test } from "node:test";
import events from "../src/sections/example.json" with { type: "json" };
import { exampleThread, threadFrame } from "../src/sections/exampleThread.ts";

const example = exampleThread(events);

test("every spoken line appears once, in order, with decisions in the caller's turn", () => {
  const spoken = events.filter(event => event.type === "you" || event.type === "agent");
  assert.deepEqual(
    example.turns.flatMap(turn => turn.said.map(line => [line.role, line.text])),
    spoken.map(event => [event.type === "you" ? "caller" : "agent", event.text]),
  );
  assert.deepEqual(example.turns.map(turn => turn.steps.map(step => step.number)), [
    [], [], [1, 2], [3], [4, 5], [], [6],
  ]);
  assert.equal(example.turns[3].steps[0].decided, "refused", "too much is said before there is a price");
  assert.equal(example.turns[6].steps[0].moved, true);
});

test("the silent preview waits before opening, holds each turn and stops on the final reply", () => {
  assert.deepEqual(threadFrame(example, -1), { active: 0, through: -1, wait: 450 });
  assert.deepEqual(example.lines.map((_, i) => threadFrame(example, i).wait), [
    5000, 1700, 5000, 1700, 5000, 1700, 5000, 1700, 5000, 1700, 5000, 1700, null,
  ]);
});

test("each spoken line of the preview selects its turn, skipping tool events without losing their positions", () => {
  assert.deepEqual(example.lines.map((_, line) => threadFrame(example, line).through),
    [0, 1, 2, 3, 6, 7, 9, 10, 13, 14, 15, 16, 18]);
  for (const line of example.lines.keys()) {
    assert.equal(threadFrame(example, line).active, Math.ceil(line / 2));
  }
});
