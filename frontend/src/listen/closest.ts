/** Whether one of the voices is close to the microphone: the caller, and not the singer or the next table.
 *
 * The speech network can't say. It's sure of anybody who speaks, and often of who sings. But what it knows of a sound also tells dry
 * from echoing and spoken from sung. This small layer on top of it was taught which of that is the caller, in made-up rooms
 * (evals/loud-room/teach.py). It has a memory of its own, so it gets to know the room it is in.
 *
 * The clerk's own voice out of a phone's loudspeaker is close too. This one isn't asked about it (over-him.ts knows how loud he is), but it's
 * told when he speaks, so that it doesn't take him for the voice to listen for. */
import { ABOUT, unpack, type Shape } from "./speech.ts";

const SIZE = 32;
export const INPUTS = ABOUT + 1;
const SHAPES: Shape[] = [
  [SIZE, INPUTS, 1],
  [3 * SIZE, SIZE, 1],
  [3 * SIZE, SIZE, 1],
  [1, SIZE, 1],
];

export type Closest = {
  /** What the speech network made of the next 32 ms (`about`), and how loud the clerk was meanwhile, 0 to 1. Gives how sure this one is
   * that somebody speaks close by. */
  hear: (about: Float32Array, his: number) => number;
  /** Starts its memory afresh. */
  forget: () => void;
};

const sigmoid = (x: number) => 1 / (1 + Math.exp(-x));

/** What it's given for 32 ms, `his` being how loud the clerk was. evals/loud-room/about.ts teaches it with the same. */
export function inputs(about: Float32Array, his: number, into: Float32Array) {
  into.set(about);
  into[ABOUT] = Math.log10(his + 0.003) / 2;
}

export function closest(file: ArrayBuffer): Closest {
  const usual = new Float32Array(file, 0, 2 * INPUTS); // The middle of each input, and how far it goes from there.
  const [input, fromInput, fromBefore, last] = unpack(file, 8 * INPUTS, SHAPES);
  const now = new Float32Array(SIZE);
  const state = new Float32Array(SIZE);
  const gates = new Float32Array(3 * SIZE);
  const row = (layer: typeof input, o: number, values: Float32Array) => {
    let sum = 0;
    for (let i = 0; i < values.length; i++) sum += layer.weights[o * values.length + i] * values[i];
    return sum;
  };
  const scaled = new Float32Array(INPUTS);

  return {
    hear(about, his) {
      inputs(about, his, scaled);
      for (let i = 0; i < INPUTS; i++) scaled[i] = (scaled[i] - usual[i]) / usual[INPUTS + i];
      for (let o = 0; o < SIZE; o++) now[o] = Math.tanh(input.bias[o] + row(input, o, scaled));
      for (let g = 0; g < gates.length; g++) gates[g] = fromInput.bias[g] + row(fromInput, g, now);
      let answer = last.bias[0];
      const next = state.slice();
      for (let i = 0; i < SIZE; i++) {
        const update = sigmoid(gates[i] + row(fromBefore, i, state));
        const reset = sigmoid(gates[SIZE + i] + row(fromBefore, SIZE + i, state));
        const wanted = Math.tanh(gates[2 * SIZE + i] + reset * row(fromBefore, 2 * SIZE + i, state));
        next[i] = (1 - update) * state[i] + update * wanted;
        answer += last.weights[i] * next[i];
      }
      state.set(next);
      return sigmoid(answer);
    },
    forget: () => void state.fill(0),
  };
}
