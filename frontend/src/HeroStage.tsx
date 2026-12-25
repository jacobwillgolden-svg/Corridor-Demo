import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from "react";
import type { Hero, Mood } from "./hero/hero";
import { CALL, HERO } from "./stills";
import { fetched } from "./ui/room";
import { Still, useScene } from "./ui/Scene";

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

/** Until the words and the button have come in. To start a scene keeps a slow phone busy, and they would stand still half-way. */
async function entered() {
  const all = document.querySelector(".hero-copy")?.getAnimations({ subtree: true }) ?? [];
  await Promise.allSettled(all.filter((one) => one.effect?.getTiming().iterations !== Infinity).map((one) => one.finished));
}

/** The scene at the top of the page. The words and the button never wait for it: at first there is only a shadow of it, which the page
 *  brings along, then its still picture or the scene itself, as the connection allows. */
export const HeroStage = forwardRef<HeroHandle>(function HeroStage(_, ref) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const heroRef = useRef<Hero | null>(null);
  const now = useRef<{ mood: ClerkMood; call: boolean }>({ mood: "waiting", call: false });
  const [up, setUp] = useState(false);
  const [call, setCall] = useState(false);
  const [drawn, setDrawn] = useState(false);
  const [cant, setCant] = useState(false);
  const { draw, still } = useScene(up, drawn);
  const pictured = useRef(false);
  pictured.current ||= still;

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
      setCall(on);
      heroRef.current?.call(on);
    },
  }));

  useEffect(() => setUp(true), []);

  useEffect(() => {
    if (!draw) return;
    let gone = false;
    fetched(() => import("./hero/hero"))
      .then(async ({ createHero }) => {
        await entered();
        if (gone || !canvasRef.current) return;
        const hero = await createHero(canvasRef.current, (on) => !gone && setDrawn(on), () => pictured.current && !now.current.call);
        if (gone) return hero.dispose();
        heroRef.current = hero;
        hero.mood(now.current.mood);
        hero.call(now.current.call);
      })
      .catch((cause) => {
        console.warn("The scene can't be drawn here.", cause); // The call works without it.
        if (!gone) setCant(true);
      });
    return () => {
      gone = true;
      heroRef.current?.dispose();
      heroRef.current = null;
      setDrawn(false);
    };
  }, [draw]);

  return (
    <>
      <div className="hero-soft" />
      {still || cant ? <Still key={call ? "call" : "start"} files={call ? CALL : HERO} className="fallback" away={drawn} /> : null}
      <canvas
        ref={canvasRef}
        className={`hero-canvas${drawn ? " drawn" : ""}`}
        role="img"
        aria-label="A chain of printed paper cubes rises from white paper dunes"
      />
    </>
  );
});
