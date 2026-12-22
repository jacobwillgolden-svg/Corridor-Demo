import { forwardRef, useEffect, useImperativeHandle, useRef } from "react";
import { isStill } from "../ui/motion";

export type WaveHandle = { mic: (level: number) => void; voice: (level: number) => void; cut: () => void };

const CALLER = [77, 159, 255];
const CLERK = [0, 196, 255];
const CUT = [224, 161, 90];
const CUT_MS = 2200;
const GAP = 7; // From one line to the next.

/** What is heard on the line, his voice and the caller's. A stopped sentence turns amber and goes flat halfway. */
export const Waveform = forwardRef<WaveHandle>(function Waveform(_, ref) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const levels = useRef({ mic: 0, voice: 0, cutAt: -CUT_MS });

  useImperativeHandle(ref, () => ({
    mic: (level) => { levels.current.mic = level; },
    voice: (level) => { levels.current.voice = level; },
    cut: () => { levels.current.cutAt = performance.now(); },
  }));

  useEffect(() => {
    const canvas = canvasRef.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;
    const still = isStill();
    const past = new Float32Array(160); // How loud it was, newest first. Each step runs outward from the middle.
    let frame = 0;
    let stepped = 0;
    let loud = 0;
    let share = 1; // 1 is his colour, 0 the caller's.
    let width = 0;
    let height = 0;

    const size = () => {
      const ratio = Math.min(window.devicePixelRatio, 2);
      width = canvas.clientWidth;
      height = canvas.clientHeight;
      canvas.width = Math.round(width * ratio);
      canvas.height = Math.round(height * ratio);
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    };
    const observer = new ResizeObserver(size);
    observer.observe(canvas);
    size();

    const draw = (now: number) => {
      frame = requestAnimationFrame(draw);
      const { mic, voice, cutAt } = levels.current;
      const his = voice > 0.03;
      const want = his ? voice : mic;
      loud += (want - loud) * (want > loud ? 0.5 : 0.18);
      share += ((his || mic < 0.05 ? 1 : 0) - share) * 0.15;
      if (now - stepped > 34) {
        stepped = now;
        past.copyWithin(1, 0);
        past[0] = loud * (0.55 + 0.45 * Math.abs(Math.sin(now * 0.019) * Math.cos(now * 0.0071)));
      }
      const cut = Math.max(0, 1 - (now - cutAt) / CUT_MS);
      const middle = width / 2;
      const count = Math.floor(middle / GAP);
      ctx.clearRect(0, 0, width, height);
      ctx.lineWidth = 2.5;
      ctx.lineCap = "round";
      for (let i = -count; i <= count; i += 1) {
        const away = Math.abs(i);
        const fade = Math.cos((away / (count + 1)) * Math.PI * 0.5);
        const level = still ? loud : past[Math.min(past.length - 1, away)];
        const rest = still ? 0.03 : 0.035 + 0.025 * Math.sin(now * 0.0022 + i * 0.42);
        const flat = cut > 0 && i > 0 ? Math.min(1, cut * 4) : 0;
        const tall = Math.max(1, (rest + level * 0.95) * fade * (1 - flat) * (height / 2 - 2));
        const tint = (n: number) => {
          const plain = CALLER[n] + (CLERK[n] - CALLER[n]) * share;
          return Math.round(plain + (CUT[n] - plain) * (i <= 0 ? Math.min(1, cut * 3) : 0));
        };
        ctx.strokeStyle = `rgba(${tint(0)},${tint(1)},${tint(2)},${(0.28 + 0.72 * Math.min(1, level * 1.6 + fade * 0.25)) * (0.35 + 0.65 * fade)})`;
        ctx.beginPath();
        ctx.moveTo(middle + i * GAP, height / 2 - tall);
        ctx.lineTo(middle + i * GAP, height / 2 + tall);
        ctx.stroke();
      }
    };
    frame = requestAnimationFrame(draw);
    return () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
    };
  }, []);

  return <canvas ref={canvasRef} className="wave" aria-hidden="true" />;
});
