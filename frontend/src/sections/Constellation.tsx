import { useEffect, useRef } from "react";
import { isStill } from "../ui/motion";

/** Cassiopeia has five stars, one for each check. Where they stand, as shares of the sky that is free. */
const STARS = [[0.06, 0.2], [0.27, 0.62], [0.48, 0.3], [0.71, 0.74], [0.94, 0.12]] as const;
const LINK = 130; // How near two drifting points have to be for a line.
const LEVELS = 4;

type Sky = { left: number; top: number; width: number; height: number };

/** The part of the section that nothing covers: beside the words, or above them in a tall window. */
function freeSky(width: number, height: number): Sky {
  return width / height < 0.9
    ? { left: width * 0.06, top: height * 0.085, width: width * 0.88, height: height * 0.12 }
    : { left: width * 0.5, top: height * 0.09, width: width * 0.44, height: height * 0.2 };
}

/** Points that drift and join up, after AttuneDH's. Five of them are stars, and each check that holds lights the next. */
export function Constellation({ lit }: { lit: number }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const want = useRef(lit);
  const redraw = useRef<(() => void) | null>(null);
  want.current = lit;
  useEffect(() => redraw.current?.(), [lit]);

  useEffect(() => {
    const canvas = canvasRef.current;
    const ink = canvas?.getContext("2d");
    if (!canvas || !ink) return;
    const still = isStill();
    let width = 1;
    let height = 1;
    let points: { x: number; y: number; vx: number; vy: number }[] = [];
    let shown = still ? want.current : 0; // Follows `lit`, so a line is drawn rather than there at once.
    let frame = 0;
    let last = 0;
    let seen = true;

    function size() {
      const { clientWidth, clientHeight } = canvas!;
      if (!clientWidth || !clientHeight) return;
      const before = points.length ? { width, height } : null;
      width = clientWidth;
      height = clientHeight;
      const sharp = Math.min(1.5, window.devicePixelRatio || 1);
      canvas!.width = Math.round(width * sharp);
      canvas!.height = Math.round(height * sharp);
      ink!.setTransform(sharp, 0, 0, sharp, 0, 0);
      if (before) points.forEach((p) => { p.x *= width / before.width; p.y *= height / before.height; });
      else {
        const count = Math.round(Math.min(58, Math.max(22, (width * height) / 22000)));
        points = Array.from({ length: count }, () => ({
          x: Math.random() * width, y: Math.random() * height * 0.62,
          vx: (Math.random() - 0.5) * 11, vy: (Math.random() - 0.5) * 8,
        }));
      }
      draw(0);
    }

    function draw(seconds: number) {
      const pen = ink!;
      pen.clearRect(0, 0, width, height);
      const floor = height * 0.62;
      for (const p of points) {
        p.x += p.vx * seconds;
        p.y += p.vy * seconds;
        if (p.x < 0 || p.x > width) p.vx = Math.abs(p.vx) * (p.x < 0 ? 1 : -1);
        if (p.y < 0 || p.y > floor) p.vy = Math.abs(p.vy) * (p.y < 0 ? 1 : -1);
      }
      const links = Array.from({ length: LEVELS }, () => new Path2D());
      const dots = new Path2D();
      points.forEach((a, i) => {
        dots.moveTo(a.x + 1.2, a.y);
        dots.arc(a.x, a.y, 1.2, 0, Math.PI * 2);
        for (let j = i + 1; j < points.length; j++) {
          const b = points[j];
          const far = Math.hypot(a.x - b.x, a.y - b.y);
          if (far >= LINK) continue;
          const path = links[Math.min(LEVELS - 1, Math.floor((1 - far / LINK) * LEVELS))];
          path.moveTo(a.x, a.y);
          path.lineTo(b.x, b.y);
        }
      });
      pen.lineWidth = 1;
      links.forEach((path, level) => {
        pen.strokeStyle = `rgba(122, 167, 255, ${((level + 0.5) / LEVELS) * 0.2})`;
        pen.stroke(path);
      });
      pen.fillStyle = "rgba(157, 187, 216, 0.4)";
      pen.fill(dots);

      const sky = freeSky(width, height);
      const stars = STARS.map(([x, y]) => [sky.left + x * sky.width, sky.top + y * sky.height] as const);
      pen.lineWidth = 1.6;
      pen.lineCap = "round";
      pen.strokeStyle = "rgba(0, 196, 255, 0.75)";
      pen.beginPath();
      for (let i = 1; i < stars.length; i++) {
        const part = Math.min(1, Math.max(0, shown - i)); // The line to a star is drawn before the star lights.
        if (!part) break;
        const [ax, ay] = stars[i - 1];
        const [bx, by] = stars[i];
        pen.moveTo(ax, ay);
        pen.lineTo(ax + (bx - ax) * part, ay + (by - ay) * part);
      }
      pen.stroke();
      stars.forEach(([x, y], i) => {
        const on = Math.min(1, Math.max(0, shown - i));
        if (on > 0) {
          const glow = pen.createRadialGradient(x, y, 0, x, y, 20);
          glow.addColorStop(0, `rgba(0, 196, 255, ${0.5 * on})`);
          glow.addColorStop(1, "rgba(0, 196, 255, 0)");
          pen.fillStyle = glow;
          pen.fillRect(x - 20, y - 20, 40, 40);
        }
        pen.beginPath();
        pen.arc(x, y, 2.4 + 1.8 * on, 0, Math.PI * 2);
        pen.fillStyle = on > 0.5 ? "#dceeff" : "rgba(157, 187, 216, 0.75)";
        pen.fill();
      });
    }

    function step(now: number) {
      const seconds = Math.min(0.05, last ? (now - last) / 1000 : 0);
      last = now;
      const to = want.current;
      shown += (to - shown) * (1 - Math.exp(-seconds * 5));
      if (Math.abs(to - shown) < 0.005) shown = to;
      draw(seconds);
      frame = requestAnimationFrame(step);
    }
    function sync() {
      cancelAnimationFrame(frame);
      frame = 0;
      last = 0;
      if (seen && !document.hidden && !still) frame = requestAnimationFrame(step);
    }
    redraw.current = () => {
      if (!still) return;
      shown = want.current;
      draw(0);
    };
    const sizes = new ResizeObserver(size);
    sizes.observe(canvas);
    const views = new IntersectionObserver(([entry]) => { seen = entry.isIntersecting; sync(); });
    views.observe(canvas);
    document.addEventListener("visibilitychange", sync);
    size();
    sync();
    return () => {
      cancelAnimationFrame(frame);
      sizes.disconnect();
      views.disconnect();
      document.removeEventListener("visibilitychange", sync);
      redraw.current = null;
    };
  }, []);

  return <canvas className="rule-sky" ref={canvasRef} aria-hidden="true" />;
}
