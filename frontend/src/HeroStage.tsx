import { forwardRef, useEffect, useImperativeHandle, useRef } from "react";
import { createHero, type Hero, type Mood } from "./hero/hero";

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

  useImperativeHandle(ref, () => ({
    say: (text) => heroRef.current?.say(text),
    lock: () => heroRef.current?.lock(),
    shred: () => heroRef.current?.shred(),
    mood: (mood) => heroRef.current?.mood(mood),
    voice: (level) => heroRef.current?.voice(level),
    refuse: () => heroRef.current?.refuse(),
    call: (on) => heroRef.current?.call(on),
  }));

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    let hero: Hero;
    try {
      hero = createHero(canvas);
    } catch (cause) {
      console.warn("The scene can't be drawn here.", cause); // The call works without it.
      return;
    }
    heroRef.current = hero;
    hero.mood("waiting");
    return () => {
      hero.dispose();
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
