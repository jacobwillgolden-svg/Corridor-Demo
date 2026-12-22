/**
 * Crater mode: whether the reader has found the way into the hex globe.
 *
 * The switch is a secret cell of the hex lattice (THE GLOBE CELL in HexField,
 * beside the Agencies page's headline) and the thing it
 * switches is drawn by RegulatoryGlobe. It lives outside React for one reason: both ends read this from inside a frame loop rather than from a
 * render, and a context would re-render the whole route to flip one boolean the
 * loops could simply read.
 *
 * ---- WHY THIS PAIR IS NOT CALLED `armed` ----
 *
 * `whip.armed()` means "the stick COULD be picked up right now". The brief for
 * this egg uses "armed" for the other half of the same idea - "the egg IS on".
 * Calling both pairs `armed` would read correctly in each file alone and invert
 * the moment the two are read together, so the capability here is
 * `ready`/`allow` and the state is `get`/`set`.
 *
 * ---- THE GLOBE OWNS THE VETO ----
 *
 * `allow` is written by RegulatoryGlobe, because it is the only thing that
 * knows whether a WebGL context was obtained, whether reduced motion is on, and
 * whether the frame budget is holding. The glyph only reads it.
 *
 * That ownership is also what makes two of the brief's requirements cost no
 * code. The globe is lazy-loaded and mounted by Agencies alone, so `ready` is
 * false until its chunk arrives and false again the moment the reader leaves
 * the page - which is "no WebGL, so the click does nothing" and "route change
 * disarms", both for free and both without this module or the glyph knowing
 * that routes exist.
 */

type Listener = () => void;

let on = false;
let ready = false;
const listeners = new Set<Listener>();

function announce() {
  listeners.forEach((l) => l());
}

export const crater = {
  get: () => on,
  set(next: boolean) {
    // Never on while the globe says it cannot be: the glyph is clickable on
    // machines the effect will not run on, and a toggle that lit the mark
    // without opening anything would read as broken rather than as hidden.
    const want = next && ready;
    if (want === on) return;
    on = want;
    announce();
  },
  toggle() {
    crater.set(!on);
  },
  subscribe(l: Listener) {
    listeners.add(l);
    return () => {
      listeners.delete(l);
    };
  },

  /** Whether the egg could be turned on at all. Read every frame by the globe
   *  and on every render by the glyph, so it notifies like the state does. */
  ready: () => ready,
  allow(next: boolean) {
    if (next === ready) return;
    ready = next;
    // Losing the capability puts the egg out. The globe calls this on its way
    // out, and an egg left on would survive as a flag with nothing behind it -
    // then re-arm itself the next time the page was opened.
    if (!ready) on = false;
    announce();
  },
};
