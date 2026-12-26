import { useEffect, useRef } from "react";
import { isStill } from "../ui/motion";
import { fetched, line, onceFree } from "../ui/room";
import { ART } from "./art";
import type { CoinView } from "./view";

/** A coin in a line of text: a still picture, and it stays one. */
export function SmallCoin({ what }: { what: string }) {
  const art = ART[what];
  return art ? <img className="coin-small" src={art.small} alt="" width={18} height={18} draggable={false} /> : null;
}

const LEAST = 32; // Page pixels. Smaller than this, nobody would see it turn.

/**
 * A coin on the price card. A still picture first. Once the page has nothing better to do its model takes the picture's
 * place, in the same pose and light: it turns once when `moved` becomes true, and by hand at any time. On a weak line the
 * call needs all there is, and the picture stays. `onTap`: what a tap does on the box that it lies on.
 */
export function Coin({ what, moved, onTap }: { what: string; moved: boolean; onTap?: () => void }) {
  const holder = useRef<HTMLSpanElement>(null);
  const view = useRef<CoinView | null>(null);
  const hasMoved = useRef(moved);
  const art = ART[what];
  const model = art?.model;

  useEffect(() => {
    const element = holder.current;
    if (!element || !model || isStill() || line() !== "good" || element.clientWidth < LEAST) return;
    let gone = false;
    const forget = onceFree(() => {
      fetched(() => import("./view"))
        .then(({ showCoin }) => showCoin(element, model, () => gone))
        .then((made) => {
          if (gone) made?.dispose();
          else view.current = made;
        })
        .catch((cause) => console.warn("The coin stays a picture.", cause));
    });
    return () => {
      gone = true;
      forget();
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
    <span className="coin" ref={holder} aria-hidden="true" onClick={onTap}>
      <img src={art.still} alt="" width={48} height={48} draggable={false} />
    </span>
  );
}
