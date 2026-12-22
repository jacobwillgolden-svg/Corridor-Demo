/**
 * Sharpen mode: the Agencies globe's third look, and its third egg.
 *
 * NOW THE DEFAULT: RegulatoryGlobe switches it on as soon as its models are in
 * (THE DEFAULT LOOK there), and the hex planet became an egg of its own
 * (lib/hexGlobe). This cell survives as the way back from the other two.
 *
 * The second egg (lib/hologram) rebuilds the planet as square pixels of
 * light. This one rebuilds it the way the landing's "How it works" objects
 * load (JourneyHologram): first as tiny glowing hex cells, then, a moment
 * later, a line climbs through it and it sharpens into smooth light - a skin
 * lit at its silhouette, crisp coastlines, the graticule.
 *
 * Same shape as `crater` and `hologram`, for the same reasons, and read the
 * same way: the glyph that flips it lives in the page's lattice (HexField,
 * LiveHexField) and the thing it flips is drawn by RegulatoryGlobe.
 *
 * ---- THE GLOBE OWNS THE VETO ----
 *
 * `allow` is written by RegulatoryGlobe alone, once its models have loaded,
 * and withdrawn when it unmounts - so, as with the other two, leaving the
 * page switches it off. The two holograms rebuild the same planet, so the
 * globe keeps them apart: switching one on puts the other out.
 */

type Listener = () => void;

let on = false;
let ready = false;
const listeners = new Set<Listener>();

function announce() {
  listeners.forEach((l) => l());
}

export const sharpen = {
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
    sharpen.set(!on);
  },
  subscribe(l: Listener) {
    listeners.add(l);
    return () => {
      listeners.delete(l);
    };
  },

  /** Whether the sharpening hologram could be switched on at all. */
  ready: () => ready,
  /** Whether its cell is in the lattice. It is the globe the page loads with
   *  now (RegulatoryGlobe, THE DEFAULT LOOK), so while it is up there is
   *  nothing for its cell to do and the cell steps out, as the crater's does
   *  under a hologram; it comes back as the way home from the other two. */
  offered: () => ready && !on,
  allow(next: boolean) {
    if (next === ready) return;
    ready = next;
    // Losing the capability puts it out, so it cannot survive the page as a
    // flag with nothing behind it and re-arm itself on the next visit.
    if (!ready) on = false;
    announce();
  },
};
