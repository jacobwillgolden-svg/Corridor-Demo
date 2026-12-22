import { useEffect, useState, type CSSProperties } from "react";
import { isStill } from "../ui/motion";

/** One thing that comes back once the line has been said. `picked`: the one that was chosen among several. */
type Found = { what: string; note: string; picked?: boolean };
export type Scene = { who: "Caller" | "Clerk"; line: string; found: Found[]; verdict: string };

/** One call, in five parts: what is said, and what code finds. The figures are the desk's own for $250 to Panama. */
export const SCENES: Scene[] = [
  {
    who: "Caller",
    line: "My ID is 1001, and the phone ends in 4412.",
    found: [{ what: "Customer ID", note: "matches" }, { what: "Phone digits", note: "match" }],
    verdict: "Verified",
  },
  {
    who: "Caller",
    line: "Send 250 dollars to Maria Gonzalez in Panama.",
    found: [{ what: "Limit of $5,000", note: "under it" }, { what: "Balance of $3,000", note: "covers it" }],
    verdict: "Allowed",
  },
  {
    who: "Clerk",
    line: "I compared three ways, and picked the most reliable.",
    found: [
      { what: "Local payout partner, $2.40", note: "99 in 100", picked: true },
      { what: "Bank wire, $27.40", note: "97 in 100" },
      { what: "Budget sender, $1.20", note: "91 in 100" },
    ],
    verdict: "Good for 90 seconds",
  },
  {
    who: "Clerk",
    line: "Please confirm: send $250 to Maria Gonzalez in Panama…",
    found: [{ what: "Amount, person and country", note: "as usual" }, { what: "Read-back", note: "heard to the end" }],
    verdict: "Nothing looks wrong",
  },
  {
    who: "Caller",
    line: "Yes, send it.",
    found: [{ what: "A clear yes", note: "nothing else said" }],
    verdict: "Sent, simulated",
  },
];
const A_LETTER = 26;
const THEN = 320;
const EACH = 420;

/** Types the line, then lets the findings land one by one. A new part starts from its own beginning. */
function useActed(part: number): { typed: number; landed: number } {
  const scene = SCENES[part];
  const whole = { typed: scene.line.length, landed: scene.found.length + 1 };
  const [at, setAt] = useState({ part, typed: 0, landed: 0 });
  useEffect(() => {
    if (isStill()) return;
    const { line, found } = SCENES[part];
    let timer = 0;
    let typed = 0;
    let landed = 0;
    const next = () => {
      if (typed < line.length) typed += 1;
      else landed += 1;
      setAt({ part, typed, landed });
      if (landed > found.length) return;
      timer = window.setTimeout(next, typed < line.length ? A_LETTER : landed ? EACH : THEN);
    };
    setAt({ part, typed: 0, landed: 0 });
    timer = window.setTimeout(next, THEN);
    return () => window.clearTimeout(timer);
  }, [part]);
  if (isStill()) return whole;
  return at.part === part ? at : { typed: 0, landed: 0 };
}

/** The call beside the checks: a line types itself, and what code finds lands on a rail under it. */
export function Acted({ part }: { part: number }) {
  const scene = SCENES[part];
  const { typed, landed } = useActed(part);
  return (
    <div className="acted" aria-hidden="true">
      <p className="acted-who">{scene.who} says</p>
      <p className="acted-line">
        {scene.line.slice(0, typed)}
        <i className={typed < scene.line.length ? "" : "rest"} />
        <span>{scene.line.slice(typed)}</span>
      </p>
      <ul className="acted-found" key={part} style={{ "--landed": Math.min(landed, scene.found.length) / scene.found.length } as CSSProperties}>
        {scene.found.map((one, i) => (
          <li key={one.what} className={`${i < landed ? "in" : ""}${one.picked ? " picked" : ""}`}>
            <span>{one.what}</span>
            <em>{one.note}</em>
          </li>
        ))}
      </ul>
      <p className={`acted-verdict${landed > scene.found.length ? " in" : ""}`}>{scene.verdict}</p>
    </div>
  );
}
