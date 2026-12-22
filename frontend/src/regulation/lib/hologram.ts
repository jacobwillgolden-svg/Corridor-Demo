/**
 * Hologram mode: whether the Agencies globe is the hex crust or the projector's
 * holographic planet.
 *
 * The second egg on Agencies. The first (lib/crater) presses a dent into the
 * crust; this one changes what the globe IS. At rest the globe is the pure hex
 * planet with no glow. Switched on, the projector beneath it spools up and
 * rebuilds the planet as light, from the bottom up.
 *
 * Same shape as `crater`, for the same reasons, and read the same way: the
 * glyph that flips it lives in the page's lattice (HexField) and the thing it
 * flips is drawn by RegulatoryGlobe, both from inside frame loops.
 *
 * ---- THE GLOBE OWNS THE VETO ----
 *
 * `allow` is written by RegulatoryGlobe alone: it is the only thing that knows
 * a WebGL context exists and the hologram model loaded. The globe is lazy and
 * Agencies is the only page that mounts it, so `ready` is false everywhere else
 * and false again the moment the reader leaves - "route change switches it
 * off" for free, as it is for the crater.
 */

type Listener = () => void;

let on = false;
let ready = false;
const listeners = new Set<Listener>();

function announce() {
  listeners.forEach((l) => l());
}

export const hologram = {
  get: () => on,
  set(next: boolean) {
    // Never on while the globe says it cannot be: a lit glyph that changed
    // nothing would read as broken rather than as hidden.
    const want = next && ready;
    if (want === on) return;
    on = want;
    announce();
  },
  toggle() {
    hologram.set(!on);
  },
  subscribe(l: Listener) {
    listeners.add(l);
    return () => {
      listeners.delete(l);
    };
  },

  /** Whether the hologram could be switched on at all. */
  ready: () => ready,
  allow(next: boolean) {
    if (next === ready) return;
    ready = next;
    // Losing the capability puts it out, so it cannot survive the page as a
    // flag with nothing behind it and re-arm itself on the next visit.
    if (!ready) on = false;
    announce();
  },
};
