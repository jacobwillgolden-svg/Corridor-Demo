/** His voice comes in four bits a sample instead of sixteen (IMA ADPCM): 96 kilobits a second, where a weak line carries 300 and the
 * plain sound needs 384. backend/app/transport/small_sound.py packs it. */

const STEPS = [
  7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66, 73, 80, 88, 97, 107, 118, 130, 143, 157, 173, 190, 209, 230,
  253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724, 796, 876, 963, 1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327,
  3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442, 11487, 12635, 13899, 15289, 16818, 18500, 20350, 22385, 24623, 27086, 29794, 32767,
];
const NEXT = [-1, -1, -1, -1, 2, 4, 6, 8];
const HEAD = 4;

/** Each piece can be read alone: the sample before it, and which step comes first, then two samples a byte. */
export function unpacked(piece: ArrayBuffer): Int16Array {
  if (piece.byteLength <= HEAD) return new Int16Array(0);
  const bytes = new Uint8Array(piece);
  let at = new DataView(piece).getInt16(0, true);
  let index = Math.min(bytes[2], STEPS.length - 1);
  const out = new Int16Array(2 * (bytes.length - HEAD));
  for (let i = 0; i < out.length; i++) {
    const code = (bytes[HEAD + (i >> 1)] >> (4 * (i & 1))) & 15;
    const step = STEPS[index];
    let by = step >> 3;
    if (code & 4) by += step;
    if (code & 2) by += step >> 1;
    if (code & 1) by += step >> 2;
    at = Math.max(-32768, Math.min(32767, code & 8 ? at - by : at + by));
    index = Math.max(0, Math.min(STEPS.length - 1, index + NEXT[code & 7]));
    out[i] = at;
  }
  return out;
}
