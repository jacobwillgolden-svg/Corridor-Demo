import { forwardRef, useEffect, useImperativeHandle, useRef } from "react";
import type { Hero, Mood } from "./hero/hero";

export type ClerkMood = Mood;

export type HeroHandle = {
  say: (text: string) => void;
  lock: () => void;
  shred: () => void;
  mood: (mood: ClerkMood) => void;
  voice: (level: number) => void;
  refuse: () => void;
  /** The chain makes way for the globe while a call is on. */
  call: (on: boolean) => void;
};

export const HeroStage = forwardRef<HeroHandle>(function HeroStage(_, ref) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const heroRef = useRef<Hero | null>(null);
  const now = useRef<{ mood: ClerkMood; call: boolean }>({ mood: "waiting", call: false });

  useImperativeHandle(ref, () => ({
    say: (text) => heroRef.current?.say(text),
    lock: () => heroRef.current?.lock(),
    shred: () => heroRef.current?.shred(),
    mood: (mood) => {
      now.current.mood = mood;
      heroRef.current?.mood(mood);
    },
    voice: (level) => heroRef.current?.voice(level),
    refuse: () => heroRef.current?.refuse(),
    call: (on) => {
      now.current.call = on;
      heroRef.current?.call(on);
    },
  }));

  useEffect(() => {
    let gone = false;
    // The words and the button come first. On a slow line they waited eight seconds for the 3D library.
    import("./hero/hero")
      .then(({ createHero }) => {
        if (gone || !canvasRef.current) return;
        const hero = createHero(canvasRef.current);
        heroRef.current = hero;
        hero.mood(now.current.mood);
        hero.call(now.current.call);
      })
      .catch((cause) => console.warn("The scene can't be drawn here.", cause)); // The call works without it.
    return () => {
      gone = true;
      heroRef.current?.dispose();
      heroRef.current = null;
    };
  }, []);

  return (
    <canvas
      ref={canvasRef}
      className="hero-canvas"
      role="img"
      aria-label="A chain of printed paper cubes rises from white paper dunes"
    />
  );
});
