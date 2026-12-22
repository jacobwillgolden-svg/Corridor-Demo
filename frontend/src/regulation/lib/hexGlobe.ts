/**
 * Hex mode: whether the Agencies globe is the plated hex planet.
 *
 * The hex planet was the globe once, and every egg was a way off it. Since the
 * sharpening hologram (lib/sharpen) became what the page loads with, it is the
 * other way round: the hex planet is the egg, found at its own cell in the
 * lattice (HexField, LiveHexField), and the crater (lib/crater) lives inside
 * it - its cell only exists while the crust is up to dent.
 *
 * Same shape as `crater`, `hologram` and `sharpen`, for the same reasons, and
 * read the same way: the glyph that flips it lives in the lattice and the thing
 * it flips is drawn by RegulatoryGlobe.
 *
 * ---- THE GLOBE OWNS THE VETO ----
 *
 * `allow` is written by RegulatoryGlobe alone, once the sharpening hologram's
 * models are in: until the page has its default look there is nothing to step
 * off it TO, and without that look the hex planet is simply the globe. The
 * globe also keeps the three looks apart - switching this on puts both
 * holograms out, and switching it off hands the planet back to the default.
 */

type Listener = () => void;

let on = false;
let ready = false;
const listeners = new Set<Listener>();

function announce() {
  listeners.forEach((l) => l());
}

export const hexGlobe = {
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
    hexGlobe.set(!on);
  },
  subscribe(l: Listener) {
    listeners.add(l);
    return () => {
      listeners.delete(l);
    };
  },

  /** Whether the hex planet could be switched to at all. */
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
