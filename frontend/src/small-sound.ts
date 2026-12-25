/** Speech at a quarter of its size, for a weak line: 4 bits for each sample instead of 16 (IMA ADPCM). Each piece stands by itself: its
 *  first four bytes are its first sample and how wide the steps are. The server does the same in backend/app/small_sound.py. */

const STEPS = [
  7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66, 73, 80, 88, 97, 107, 118, 130, 143, 157, 173, 190, 209, 230,
  253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724, 796, 876, 963, 1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327,
  3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442, 11487, 12635, 13899, 15289, 16818, 18500, 20350, 22385, 24623, 27086, 29794, 32767,
];
const WIDER = [-1, -1, -1, -1, 2, 4, 6, 8];

const within = (value: number, least: number, most: number) => Math.min(most, Math.max(least, value));
const added = (code: number, at: number) => (((2 * (code & 7) + 1) * STEPS[at]) >> 3) * (code & 8 ? -1 : 1);

/** 16-bit sound made small, and the step to begin the next piece with, so that it starts as fine as this one ended. */
export function squeeze(pcm: Int16Array, at = 0): { small: ArrayBuffer; at: number } {
  const small = new ArrayBuffer(4 + Math.ceil(pcm.length / 2));
  const head = new DataView(small), codes = new Uint8Array(small, 4);
  let now = pcm[0] ?? 0;
  head.setInt16(0, now, true);
  head.setUint8(2, at);
  for (let i = 0; i < codes.length * 2; i++) {
    const off = pcm[Math.min(i, pcm.length - 1)] - now;
    const code = Math.min(7, Math.floor((4 * Math.abs(off)) / STEPS[at])) | (off < 0 ? 8 : 0);
    now = within(now + added(code, at), -32768, 32767);
    at = within(at + WIDER[code & 7], 0, 88);
    codes[i >> 1] |= i % 2 ? code << 4 : code;
  }
  return { small, at };
}

export function unfold(small: ArrayBuffer): Int16Array<ArrayBuffer> {
  if (small.byteLength < 5) return new Int16Array(0);
  const head = new DataView(small), codes = new Uint8Array(small, 4);
  const pcm = new Int16Array(codes.length * 2);
  let now = head.getInt16(0, true), at = within(head.getUint8(2), 0, 88);
  for (let i = 0; i < pcm.length; i++) {
    const code = i % 2 ? codes[i >> 1] >> 4 : codes[i >> 1] & 15;
    now = within(now + added(code, at), -32768, 32767);
    at = within(at + WIDER[code & 7], 0, 88);
    pcm[i] = now;
  }
  return pcm;
}
