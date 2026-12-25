import { useEffect, useRef, useState, useSyncExternalStore } from "react";

export const isStill = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Counts up to a number when it changes, so the eye catches that it is new. */
export function useCount(value: number, ms = 650): number {
  const [shown, setShown] = useState(isStill() ? value : 0);
  const from = useRef(0);
  useEffect(() => {
    if (isStill()) {
      setShown(value);
      return;
    }
    const start = performance.now();
    const before = from.current;
    let frame = 0;
    const step = (now: number) => {
      const t = Math.min(1, Math.max(0, (now - start) / ms));
      from.current = t < 1 ? before + (value - before) * (1 - (1 - t) ** 3) : value;
      setShown(from.current);
      if (t < 1) frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [value, ms]);
  return shown;
}

/** Marks an element once it has come into view; the styles move it in from there. */
export function useReveal<E extends HTMLElement>(share = 0.15) {
  const ref = useRef<E>(null);
  const [seen, setSeen] = useState(false);
  useEffect(() => {
    const element = ref.current;
    if (!element || seen) return;
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) setSeen(true);
      },
      { threshold: share, rootMargin: "0px 0px -8% 0px" },
    );
    observer.observe(element);
    return () => observer.disconnect();
  }, [seen, share]);
  return { ref, seen };
}

/** True while the element is near the screen. What costs a lot to draw lives only then. */
export function useNear<E extends HTMLElement>(margin = "400px") {
  const ref = useRef<E>(null);
  const [near, setNear] = useState(false);
  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    let timer = 0;
    const observer = new IntersectionObserver(
      ([entry]) => {
        window.clearTimeout(timer);
        if (entry.isIntersecting) setNear(true);
        else timer = window.setTimeout(() => setNear(false), 1500);
      },
      { rootMargin: `${margin} 0px` },
    );
    observer.observe(element);
    return () => {
      window.clearTimeout(timer);
      observer.disconnect();
    };
  }, [margin]);
  return { ref, near };
}

const PHONE = "(max-width: 699px), (max-width: 899px) and (max-height: 500px)";
const SIDEWAYS = "(min-width: 500px) and (max-width: 899px) and (max-height: 500px) and (orientation: landscape)";

function useMedia(media: string): boolean {
  return useSyncExternalStore(
    (changed) => {
      const query = window.matchMedia(media);
      query.addEventListener("change", changed);
      return () => query.removeEventListener("change", changed);
    },
    () => window.matchMedia(media).matches,
  );
}

/** A phone gets a shorter page, with the long lists folded. */
export const usePhone = () => useMedia(PHONE);

export const useReducedMotion = () => useMedia("(prefers-reduced-motion: reduce)");

/** A phone on its side, too low for the cube and the words together. */
export const usePhoneSideways = () => useMedia(SIDEWAYS);

/** Wide enough for the words beside the cube. Narrower, they stand under it (App.css, 899px). */
export const useWide = () => useMedia("(min-width: 900px)");
