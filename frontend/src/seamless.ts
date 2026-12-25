/** Brings his voice to the speaker's own rate, a piece at a time and without a seam. Left to itself, Safari works each piece out alone,
 * and where two of them meet there can be a tick. */
export function seamless(from: number, to: number) {
  const step = from / to; // Of his samples, for each of the speaker's.
  let last = [0, 0, 0]; // The end of the piece before.
  let at = 0; // Where the next sample is, counted from the second of those three.

  return {
    /** A smooth curve through his samples. The last two wait for the next piece. */
    next(samples: Int16Array): Float32Array {
      const all = new Float32Array(samples.length + 3);
      all.set(last);
      for (let i = 0; i < samples.length; i++) all[i + 3] = samples[i] / 32768;
      const most = samples.length; // As far as there are two samples on either side.
      const out = new Float32Array(Math.max(0, Math.ceil((most - at) / step)));
      for (let i = 0; i < out.length; i++, at += step) {
        const k = Math.min(most - 1, Math.max(0, Math.floor(at))); // The steps don't add up to the last digit.
        const t = at - k;
        const [a, b, c, d] = [all[k], all[k + 1], all[k + 2], all[k + 3]];
        out[i] = b + 0.5 * t * (c - a + t * (2 * a - 5 * b + 4 * c - d + t * (3 * (b - c) + d - a)));
      }
      at -= most;
      last = [...all.subarray(-3)];
      return out;
    },
    /** What comes next has nothing to do with what was before. */
    afresh() {
      last = [0, 0, 0];
      at = 0;
    },
  };
}
