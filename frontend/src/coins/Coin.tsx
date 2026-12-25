import { useEffect, useRef } from "react";
import { isStill } from "../ui/motion";
import { ART } from "./art";
import type { CoinView } from "./view";
import "./coins.css";

/** A coin in a line of text: a still picture, and it stays one. */
export function SmallCoin({ what }: { what: string }) {
  const art = ART[what];
  return art ? <img className="coin-small" src={art.small} alt="" width={20} height={20} draggable={false} /> : null;
}

type Line = { saveData?: boolean; effectiveType?: string };

/** Whether the model is worth fetching: not for someone who wants no motion, saves data or is on a slow line. */
function mayTurn(): boolean {
  const line = (navigator as { connection?: Line }).connection;
  return !isStill() && !line?.saveData && !/2g|3g/.test(line?.effectiveType ?? "");
}

const LEAST = 32; // Page pixels. Smaller than this, nobody would see it turn.

/**
 * A coin on the price card. A still picture first. Once the page has nothing better to do its model takes the picture's
 * place, in the same pose and light: it turns once when `moved` becomes true, and by hand at any time.
 */
export function Coin({ what, moved }: { what: string; moved: boolean }) {
  const holder = useRef<HTMLSpanElement>(null);
  const view = useRef<CoinView | null>(null);
  const hasMoved = useRef(moved);
  const art = ART[what];
  const model = art?.model;

  useEffect(() => {
    const element = holder.current;
    if (!element || !model || !mayTurn() || element.clientWidth < LEAST) return;
    let gone = false;
    const load = () => {
      import("./view")
        .then(({ showCoin }) => showCoin(element, model, () => gone))
        .then((made) => {
          if (gone) made?.dispose();
          else view.current = made;
        })
        .catch((cause) => console.warn("The coin stays a picture.", cause));
    };
    // Safari has no requestIdleCallback.
    const idle = "requestIdleCallback" in window;
    const wait = idle ? window.requestIdleCallback(load, { timeout: 4000 }) : window.setTimeout(load, 1200);
    return () => {
      gone = true;
      if (idle) window.cancelIdleCallback(wait);
      else window.clearTimeout(wait);
      view.current?.dispose();
      view.current = null;
    };
  }, [model]);

  useEffect(() => {
    if (moved && !hasMoved.current) view.current?.turn();
    hasMoved.current = moved;
  }, [moved]);

  if (!art) return null;
  return (
    <span className="coin" ref={holder} aria-hidden="true">
      <img src={art.still} alt="" width={48} height={48} draggable={false} />
    </span>
  );
}
