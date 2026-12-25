import { useEffect, useRef, type CSSProperties } from "react";
import bridge from "../../../design/break/bridge.webp?url";
import { NAME } from "../brand";
import small from "../stills/bridge.webp";
import { isStill, useNear } from "../ui/motion";
import { line } from "../ui/room";

/** Where the blocks of the bridge meet, and how wide the light there is, in percent of the picture. */
const JOINTS = [
  [22.3, 53.8, 11], [31.4, 47.6, 12], [39.8, 42.6, 11], [47.7, 39.6, 10.5], [55.3, 38.4, 10],
  [62.7, 39.1, 10], [69.8, 41.4, 9.5], [76.5, 45.4, 9], [82.7, 50.5, 8.5],
] as const;

export function Footer() {
  const { ref, near } = useNear<HTMLDivElement>("0px");
  const canvas = useRef<HTMLCanvasElement>(null);

  // The picture is flat. Its depth map lets the near things in it shift more than the far ones.
  useEffect(() => {
    if (!near || isStill() || line() !== "good") return;
    let stop: (() => void) | undefined;
    let gone = false;
    import("./deepPicture")
      .then(({ deepen }) => {
        if (!gone && canvas.current && ref.current) stop = deepen(canvas.current, ref.current, bridge);
      })
      .catch((cause) => console.warn("The bridge stays flat here.", cause));
    return () => {
      gone = true;
      stop?.();
    };
  }, [near, ref]);

  return (
    <footer className="foot">
      <p className="foot-name">{NAME}</p>
      <p>The company, customers, routes, balances and transfers are simulated. Demo quotes may use market rates. No real money or crypto moves.</p>
      <p>
        What it says about regulators is information, not legal advice. The regulators' globe was built for an earlier
        project. Country outlines: Natural Earth, public domain.
      </p>
      <p>
        Inspired by{" "}
        <a href="https://thesovereignchain.com/" target="_blank" rel="noreferrer">
          The Sovereign Chain
          <span className="sr-only">, in a new tab</span>
        </a>
        . What the clerk says about coins and networks is written in our own words; no text from that site is used.
      </p>
      <p>
        <a href="#call">Back to the call</a>
      </p>
      {/* The chain that left the dunes at the top of the page lands on the other side, and something crosses it. */}
      <div className={`foot-scene${near ? " crossing" : ""}`} ref={ref} aria-hidden="true">
        <img src={bridge} srcSet={`${small} 1200w, ${bridge} 1792w`} sizes="100vw" alt="" width={1792} height={1008} loading="lazy" decoding="async" />
        {near ? <canvas ref={canvas} /> : null}
        {JOINTS.map(([x, y, size], i) => (
          <i key={x} style={{ left: `${x}%`, top: `${y}%`, width: `${size}%`, "--i": i } as CSSProperties} />
        ))}
      </div>
    </footer>
  );
}
