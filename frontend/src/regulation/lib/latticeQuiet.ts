import { useEffect } from "react";

/**
 * A page that is read rather than played with can put out the lattice's
 * pointer light.
 *
 * The hex field (HexField, and LiveHexField's tiles) lights the cells under
 * the pointer in the hologram cyan on every page. Over a heading or a card
 * that is the site's character; over a student's profile, read line by line,
 * the light swept across the words as the reader moved to the next line and
 * took their contrast with it. So a reading page switches it off while it is
 * mounted, and the fields read the flag on <html>: the mesh stays, only the
 * light that follows the pointer goes.
 *
 * Counted, so a page leaving and the next arriving in the same moment (the
 * hub's tabs cross-fade) cannot switch it off under the one arriving.
 */
const ATTR = "data-lattice-quiet";
let holders = 0;

export const isLatticeQuiet = () => document.documentElement.hasAttribute(ATTR);

/** The attribute the fields watch, for their MutationObservers. */
export const LATTICE_QUIET_ATTR = ATTR;

export function useQuietLattice() {
  useEffect(() => {
    holders++;
    document.documentElement.setAttribute(ATTR, "");
    return () => {
      holders = Math.max(0, holders - 1);
      if (!holders) document.documentElement.removeAttribute(ATTR);
    };
  }, []);
}

/* ---- QUIET ZONES ----
   The same light, put out over one part of a page rather than all of it: a
   thing drawn over the wall that answers the pointer itself (the landing's
   "How it works" hologram casts the pointer's shadow into its own light).
   There, two answers to one pointer - the wall's dent and light behind, the
   hologram's shadow in front - read as neither. While the pointer is inside a
   zone the fields light nothing, exactly as on a quiet page.

   A zone is a rectangle in viewport pixels, kept up to date by its owner as
   the page scrolls (the fields read it every frame, so one moving under a
   still pointer is honoured too), and cleared by it when it goes. */
type Zone = { left: number; top: number; right: number; bottom: number };
const zones = new Map<string, Zone>();

export function setQuietZone(id: string, zone: Zone | null) {
  if (zone) zones.set(id, zone);
  else zones.delete(id);
}

export function inQuietZone(x: number, y: number) {
  for (const z of zones.values()) {
    if (x >= z.left && x <= z.right && y >= z.top && y <= z.bottom) return true;
  }
  return false;
}
