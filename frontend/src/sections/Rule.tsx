import { useEffect, useRef, useState } from "react";
import still from "../../../design/break/cubes.webp?url";
import { isStill, useNear, usePhoneSideways, useWide } from "../ui/motion";
import { Acted } from "./Acted";
import { Constellation } from "./Constellation";

const RULE = [
  "the caller is verified",
  "the account may send that amount",
  "the quote is still live",
  "the read-back played to the end",
  "everything said since is a clear yes",
];
// The cube's five turns, as a share of the way through the section. Each rule is ticked as its turn ends.
const FIRST_TURN = 0.08;
const A_TURN = 0.16;

export function Rule() {
  return usePhoneSideways() ? <PlainRule /> : <CubeRule />;
}

/** For a phone on its side. */
function PlainRule() {
  return (
    <section className="rule-band rule-plain band" aria-labelledby="rule-heading">
      <div className="rule-text">
        <p className="section-tag">The one rule</p>
        <h2 id="rule-heading">Money moves only when all five are true</h2>
        <ol className="rule-list">
          {RULE.map((rule, i) => (
            <li key={rule} className="true">
              <span aria-hidden="true">{`0${i + 1}`}</span> {rule}
            </li>
          ))}
        </ol>
        <p className="rule-after in">The model can ask. It can't send.</p>
      </div>
    </section>
  );
}

/** The one rule, as a puzzle that the scroll solves: each thing that must be true turns a layer into place, lights a star
 *  on a wide screen, and is acted out in one call. The steps on a rail and the call that plays beside them are after AttuneDH's home page. */
function CubeRule() {
  const wide = useWide(); // Narrower, the constellation would run across the cube and the words.
  const { ref, near } = useNear<HTMLElement>("500px");
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const cube = useRef<{ progress: (value: number) => void; dispose: () => void } | null>(null);
  const [done, setDone] = useState(0);
  const [part, setPart] = useState(0); // The check that is being acted out.
  const [drawn, setDrawn] = useState(() => !isStill());

  useEffect(() => {
    const section = ref.current;
    if (!section) return;
    const onScroll = () => {
      const { top, height } = section.getBoundingClientRect();
      const way = height - window.innerHeight;
      const progress = way > 0 ? Math.min(1, Math.max(0, -top / way)) : 1;
      cube.current?.progress(progress);
      setPart(Math.min(RULE.length - 1, Math.max(0, Math.floor((progress - FIRST_TURN) / A_TURN + 0.25))));
      setDone(Math.min(RULE.length, Math.max(0, Math.floor((progress - FIRST_TURN) / A_TURN + 0.12))));
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll);
    return () => {
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
    };
  }, [ref, near]);

  useEffect(() => {
    if (!near || isStill()) return;
    let gone = false;
    import("../cube/scene")
      .then(({ createCube }) => {
        if (gone || !canvasRef.current) return;
        cube.current = createCube(canvasRef.current);
        window.dispatchEvent(new Event("scroll"));
      })
      .catch((cause) => {
        console.warn("The cube can't be drawn here.", cause);
        if (!gone) setDrawn(false);
      });
    return () => {
      gone = true;
      cube.current?.dispose();
      cube.current = null;
    };
  }, [near]);

  return (
    <section className="rule-band" ref={ref} aria-labelledby="rule-heading">
      <div className="rule-stage">
        {near && drawn ? <canvas className="rule-canvas" ref={canvasRef} aria-hidden="true" /> : null}
        {drawn ? null : <img className="rule-canvas" src={still} alt="" />}
        {near && wide ? <Constellation lit={done} /> : null}
        <div className="rule-text">
          <p className="section-tag">The one rule</p>
          <h2 id="rule-heading">Money moves only when all five are true</h2>
          <ol className="rule-list">
            {RULE.map((rule, i) => (
              <li key={rule} className={i < done ? "true" : i === part ? "now" : ""}>
                <span aria-hidden="true">{`0${i + 1}`}</span> {rule}
              </li>
            ))}
          </ol>
          <p className={`rule-after${done === RULE.length ? " in" : ""}`}>The model can ask. It can't send.</p>
        </div>
        <div className="rule-side">
          <Acted part={part} />
          <p className="rule-credit">This walkthrough {wide ? "and its constellation are" : "is"} inspired by CorgiMix's AttuneDH.</p>
        </div>
      </div>
    </section>
  );
}
