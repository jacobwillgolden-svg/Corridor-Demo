import { useEffect, useRef, useState } from "react";
import { isStill } from "./motion";
import { fetched, line, onceFree } from "./room";

/** A picture for phones and, if it isn't the same, one for wide windows, each as AVIF and as WebP. tools/stills.mjs makes them. */
export type StillFiles = { phone: [avif: string, webp: string]; wide?: [avif: string, webp: string] };

/** What stands in a scene's place until it is drawn, or instead of it. It fades in once it is there, and out when it goes `away`. */
export function Still({ files, className = "", alt = "", away = false }: { files: StillFiles; className?: string; alt?: string; away?: boolean }) {
  const [here, setHere] = useState(false);
  const phones = "(max-width: 899px)";
  const wide = files.wide ?? files.phone;
  return (
    <picture>
      <source media={phones} type="image/avif" srcSet={files.phone[0]} />
      <source media={phones} srcSet={files.phone[1]} />
      <source type="image/avif" srcSet={wide[0]} />
      <source srcSet={wide[1]} />
      {/* Without a src of its own: Safari fetches that at once, before the picture has its say. */}
      <img className={`still ${className}${here && !away ? " here" : ""}`} alt={alt} decoding="async" onLoad={() => setHere(true)} />
    </picture>
  );
}

const PATIENCE_MS = 1500; // Longer than this and the still picture comes first, on a good connection too.
const FADE_MS = 700; // As .still in first.css.
const AGAIN_MS = 5000; // The connection may be better than its first files made it look.

/** When a scene may be fetched, and whether its still picture stands there. good: at once, and the picture only if that takes long.
 *  weak: the picture, and the scene once the connection has room for it. poor: the picture. */
export function useScene(near: boolean, drawn: boolean): { draw: boolean; still: boolean } {
  const [draw, setDraw] = useState(false);
  const [still, setStill] = useState(false);
  const [covered, setCovered] = useState(false); // The scene has faded in over the picture.
  useEffect(() => {
    if (!near || draw) return;
    let forget: (() => void) | undefined;
    const ask = () => {
      const now = line();
      if (now === "good") return setDraw(true);
      setStill(true);
      if (now === "weak") forget ??= onceFree(() => setDraw(true), "late");
    };
    ask();
    const timer = window.setInterval(ask, AGAIN_MS);
    return () => {
      window.clearInterval(timer);
      forget?.();
    };
  }, [near, draw]);
  useEffect(() => {
    if (!near || !draw || drawn || still) return;
    const timer = window.setTimeout(() => setStill(true), PATIENCE_MS);
    return () => window.clearTimeout(timer);
  }, [near, draw, drawn, still]);
  useEffect(() => {
    if (!drawn) return setCovered(false);
    const timer = window.setTimeout(() => setCovered(true), FADE_MS);
    return () => window.clearTimeout(timer);
  }, [drawn]);
  return { draw: draw && near, still: still && near && !covered };
}

type Drawn = { dispose: () => void };
type Props<S extends Drawn> = {
  still: StillFiles;
  /** The scene's own file, which nothing waits for: () => import("./coin").then((found) => found.drawCoin). It draws on the canvas it is
   *  given, and gives back what stops it. */
  scene: () => Promise<(canvas: HTMLCanvasElement) => S>;
  /** Whether it is near the screen: useNear() in motion.ts. */
  near: boolean;
  /** For the box that both fill, the picture and the canvas over it. It has no size of its own. */
  className?: string;
  /** The scene once it is drawn, and null when it is gone. */
  onScene?: (scene: S | null) => void;
};

/** A 3D scene or a small model in the page: its still picture first, and the scene over it when there is room for it. */
export function Scene<S extends Drawn>({ still, scene, near, className = "", onScene }: Props<S>) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [drawn, setDrawn] = useState(false);
  const [cant, setCant] = useState(isStill); // Less motion is asked for, or this browser can't draw it.
  const { draw, still: waits } = useScene(near && !cant, drawn);

  useEffect(() => {
    if (!draw) return;
    let made: S | undefined;
    let gone = false;
    fetched(scene)
      .then((start) => {
        if (gone || !canvas.current) return;
        made = start(canvas.current);
        setDrawn(true);
        onScene?.(made);
      })
      .catch((cause) => {
        console.warn("A scene can't be drawn here.", cause);
        if (!gone) setCant(true);
      });
    return () => {
      gone = true;
      made?.dispose();
      if (made) onScene?.(null);
      setDrawn(false);
    };
  }, [draw]);

  return (
    <div className={`scene ${className}`} aria-hidden="true">
      {near && (cant || waits) ? <Still files={still} away={drawn} /> : null}
      {draw && !cant ? <canvas className={drawn ? "drawn" : ""} ref={canvas} /> : null}
    </div>
  );
}
