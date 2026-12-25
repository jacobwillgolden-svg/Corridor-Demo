/** Whether somebody speaks, from 0 to 1, for every 32 ms of sound at 16 kHz.
 *
 * A small network that learned from thousands of hours what speech sounds like, so music, traffic and a fan aren't taken
 * for it however loud they are. It isn't ours: whose it is stands in public/listen/speech-LICENSE.txt. The usual way to run such
 * a network in a browser is a runtime of several megabytes. These few sums are all it takes. Whether a phone keeps up is worker.ts's question. */

export const CHUNK = 512; // Samples it takes at a time.
const CONTEXT = 64; // And the last ones of the time before.
const WINDOW = 256;
const HOP = 128;
const BINS = 129;
const STEPS = 4;
const HIDDEN = 128;
const BANDS = [1, 3, 5, 8, 12, 17, 23, 30, 39, 50, 65, 85, 129]; // Where each of twelve groups of pitches begins, 62.5 Hz a step.
export const ABOUT = HIDDEN + BANDS.length;

/** Outputs, inputs, and how many steps each output looks at. */
export type Shape = [out: number, into: number, steps: number];
/** Of each layer in speech.bin, in this order. */
const SHAPES: Shape[] = [
  [128, 129, 3],
  [64, 128, 3],
  [64, 64, 3],
  [128, 64, 3],
  [4 * HIDDEN, HIDDEN, 1],
  [4 * HIDDEN, HIDDEN, 1],
  [1, HIDDEN, 1],
];

type Layer = { out: number; into: number; steps: number; weights: Float32Array; bias: Float32Array };

/** One byte for each weight, with one scale for each output. */
export function unpack(file: ArrayBuffer, at: number, shapes: Shape[]): Layer[] {
  if (file.byteLength !== shapes.reduce((sum, [out, into, steps]) => sum + out * into * steps + 8 * out, at)) throw new Error("not these weights");
  const view = new DataView(file);
  return shapes.map(([out, into, steps]) => {
    const row = into * steps;
    const weights = new Float32Array(out * row);
    const bias = new Float32Array(out);
    for (let o = 0; o < out; o++, at += 8) {
      bias[o] = view.getFloat32(at + 4, true);
      weights.fill(view.getFloat32(at, true), o * row, (o + 1) * row);
    }
    for (let i = 0; i < weights.length; i++) weights[i] *= view.getInt8(at++);
    return { out, into, steps, weights, bias };
  });
}

/** How loud each pitch is in 256 samples. */
function spectrum() {
  const hann = Float32Array.from({ length: WINDOW }, (_, i) => 0.5 - 0.5 * Math.cos((2 * Math.PI * i) / WINDOW));
  const cos = Float32Array.from({ length: WINDOW / 2 }, (_, i) => Math.cos((2 * Math.PI * i) / WINDOW));
  const sin = Float32Array.from({ length: WINDOW / 2 }, (_, i) => -Math.sin((2 * Math.PI * i) / WINDOW));
  const order = Uint8Array.from({ length: WINDOW }, (_, i) => parseInt(i.toString(2).padStart(8, "0").split("").reverse().join(""), 2));
  const re = new Float32Array(WINDOW);
  const im = new Float32Array(WINDOW);
  return (sound: Float32Array, from: number, into: Float32Array, step: number) => {
    for (let i = 0; i < WINDOW; i++) {
      re[order[i]] = sound[from + i] * hann[i];
      im[i] = 0;
    }
    for (let half = 1; half < WINDOW; half *= 2) {
      const stride = WINDOW / (2 * half);
      for (let k = 0; k < half; k++) {
        const c = cos[k * stride];
        const s = sin[k * stride];
        for (let a = k; a < WINDOW; a += 2 * half) {
          const b = a + half;
          const x = re[b] * c - im[b] * s;
          const y = re[b] * s + im[b] * c;
          re[b] = re[a] - x;
          im[b] = im[a] - y;
          re[a] += x;
          im[a] += y;
        }
      }
    }
    for (let bin = 0; bin < BINS; bin++) into[step * BINS + bin] = Math.sqrt(re[bin] * re[bin] + im[bin] * im[bin]);
  };
}

/** Adds weights times inputs to every output. Four outputs at a time, which is three times as fast as one by one. */
function add(sums: Float32Array, weights: Float32Array, from: number, input: Float32Array, at: number, count: number, first: number, out: number) {
  for (let o = 0; o < out; o += 4) {
    const a = from + o * count;
    const b = a + count;
    const c = b + count;
    const d = c + count;
    let one = 0;
    let two = 0;
    let three = 0;
    let four = 0;
    for (let i = 0; i < count; i++) {
      const value = input[at + i];
      one += weights[a + i] * value;
      two += weights[b + i] * value;
      three += weights[c + i] * value;
      four += weights[d + i] * value;
    }
    sums[first + o] += one;
    sums[first + o + 1] += two;
    sums[first + o + 2] += three;
    sums[first + o + 3] += four;
  }
}

/** Each output looks at three steps next to each other. `stride` 2 keeps every second one. */
function convolve({ out, into, weights, bias }: Layer, input: Float32Array, steps: number, stride: number, output: Float32Array) {
  for (let step = 0; step * stride < steps; step++) {
    const first = step * out;
    output.set(bias, first);
    for (let k = 0; k < 3; k++) {
      const from = step * stride + k - 1;
      if (from >= 0 && from < steps) add(output, weights, k * out * into, input, from * into, into, first, out);
    }
    for (let o = first; o < first + out; o++) if (output[o] < 0) output[o] = 0;
  }
}

const sigmoid = (x: number) => 1 / (1 + Math.exp(-x));

export type Speech = {
  /** 512 samples from -1 to 1. Gives how sure it is that somebody speaks. */
  hear: (sound: Float32Array) => number;
  /** What it made of them, in numbers: its state, how loud each group of pitches is, and how sure it is. */
  about: Float32Array;
  /** Forget what was heard. Minutes of music dull it. */
  forget: () => void;
};

export function speech(file: ArrayBuffer): Speech {
  const [first, second, third, fourth, fromInput, fromBefore, last] = unpack(file, 0, SHAPES);
  // Kept step by step here, not output by output as in the file, so that the sums read memory in order.
  for (const layer of [first, second, third, fourth]) {
    const { out, into, weights } = layer;
    const inOrder = new Float32Array(weights.length);
    for (let o = 0; o < out; o++) for (let i = 0; i < into; i++) for (let k = 0; k < 3; k++) inOrder[(k * out + o) * into + i] = weights[(o * into + i) * 3 + k];
    layer.weights = inOrder;
  }
  const pitches = spectrum();
  const sound = new Float32Array(CONTEXT + CHUNK + CONTEXT);
  const heard = new Float32Array(STEPS * BINS);
  const one = new Float32Array(STEPS * 128);
  const two = new Float32Array(2 * 64);
  const three = new Float32Array(64);
  const four = new Float32Array(HIDDEN);
  const gates = new Float32Array(4 * HIDDEN);
  const state = new Float32Array(HIDDEN);
  const memory = new Float32Array(HIDDEN);
  const about = new Float32Array(ABOUT);

  return {
    about,
    hear(chunk) {
      sound.copyWithin(0, CHUNK, CHUNK + CONTEXT);
      sound.set(chunk, CONTEXT);
      const end = CONTEXT + CHUNK;
      for (let i = 0; i < CONTEXT; i++) sound[end + i] = sound[end - 2 - i];
      for (let step = 0; step < STEPS; step++) pitches(sound, step * HOP, heard, step);
      convolve(first, heard, 4, 1, one);
      convolve(second, one, 4, 2, two);
      convolve(third, two, 2, 2, three);
      convolve(fourth, three, 1, 1, four);
      for (let g = 0; g < gates.length; g++) gates[g] = fromInput.bias[g] + fromBefore.bias[g];
      add(gates, fromInput.weights, 0, four, 0, HIDDEN, 0, 4 * HIDDEN);
      add(gates, fromBefore.weights, 0, state, 0, HIDDEN, 0, 4 * HIDDEN);
      let answer = last.bias[0];
      for (let i = 0; i < HIDDEN; i++) {
        memory[i] = sigmoid(gates[HIDDEN + i]) * memory[i] + sigmoid(gates[i]) * Math.tanh(gates[2 * HIDDEN + i]);
        state[i] = sigmoid(gates[3 * HIDDEN + i]) * Math.tanh(memory[i]);
        if (state[i] > 0) answer += last.weights[i] * state[i];
      }
      about.set(state);
      for (let band = 0; band < BANDS.length - 1; band++) {
        let power = 0;
        for (let step = 0; step < STEPS; step++) for (let bin = BANDS[band]; bin < BANDS[band + 1]; bin++) power += heard[step * BINS + bin] ** 2;
        about[HIDDEN + band] = Math.log10(power / (STEPS * (BANDS[band + 1] - BANDS[band])) + 1e-5) / 2;
      }
      about[ABOUT - 1] = Math.max(-2, Math.min(2, answer / 4));
      return sigmoid(answer);
    },
    forget() {
      state.fill(0);
      memory.fill(0);
      sound.fill(0);
    },
  };
}
