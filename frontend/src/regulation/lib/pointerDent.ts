/**
 * The one spring the site's surfaces yield and recover on.
 *
 * Agencies's crust opens under the pointer and shuts behind it, and its dust is
 * pulled back to rest by a damped spring (RegulatoryGlobe). The homepage's live
 * lattice does the same thing to a field of tiles. The brief asked for the two
 * to share their spring rather than each carrying a copy, because two copies
 * drift: somebody retunes one, and the surfaces stop feeling like the same
 * material.
 *
 * Every rate here is PER 60Hz FRAME, and `steps` is how many of those frames
 * the last real frame stood for. That is what keeps the feel identical on a
 * 120Hz panel and on a machine dropping to 40.
 */

/** How much of the remaining gap an exponential at rate `k` closes in `steps`
 *  frames. `k = 0.28` arrives within a thousandth in about 21 frames. */
export const approach = (k: number, steps: number) =>
  1 - Math.pow(1 - k, steps);

/**
 * One step of a damped spring toward rest, over flat arrays, in place.
 *
 * This is Agencies's dust integration (`stepField`) with the curl taken out: the
 * dust folds a swirl force in between the spring and the damping, so it keeps
 * its own loop, but the spring, the damping and their scaling to `steps` are
 * these, term for term. Retune one and retune the other.
 */
export function springStep(
  pos: Float32Array,
  vel: Float32Array,
  rest: Float32Array,
  k: number,
  damp: number,
  steps: number,
) {
  const kk = k * steps;
  const dd = Math.pow(damp, steps);
  for (let i = 0; i < pos.length; i++) {
    let v = vel[i] + (rest[i] - pos[i]) * kk;
    v *= dd;
    vel[i] = v;
    pos[i] += v * steps;
  }
}
