import { forwardRef, useEffect, useImperativeHandle, useRef } from "react";
import { fetched, line } from "../ui/room";
import type { Trip } from "./drive";
import type { MoneyGlobe as Scene } from "./scene";

export type MoneyGlobeHandle = { stopped: () => void };

/** The globe beside the call. It shows where the money would go, and the money going. On a weak line the call needs all there is, and
 *  the globe stands in the still picture behind it (HeroStage.tsx). */
export const MoneyGlobe = forwardRef<MoneyGlobeHandle, { trip: Trip }>(function MoneyGlobe({ trip }, ref) {
  const host = useRef<HTMLDivElement>(null);
  const scene = useRef<Scene | null>(null);
  const now = useRef(trip);
  now.current = trip;

  useImperativeHandle(ref, () => ({ stopped: () => scene.current?.stopped() }));

  useEffect(() => {
    if (line() !== "good") return;
    let gone = false;
    fetched(() => import("./scene"))
      .then(({ createMoneyGlobe }) => {
        if (gone || !host.current) return;
        scene.current = createMoneyGlobe(host.current);
        scene.current.show(now.current);
      })
      .catch((cause) => console.warn("The globe can't be drawn here.", cause)); // The call works without it.
    return () => {
      gone = true;
      scene.current?.dispose();
      scene.current = null;
    };
  }, []);

  useEffect(() => scene.current?.show(trip), [trip]);

  return <div className="money-globe" ref={host} aria-hidden="true" />;
});
