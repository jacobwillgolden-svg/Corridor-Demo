import { useState, type CSSProperties } from "react";
import type { CallState } from "../live";
import { usePhone, useReveal } from "../ui/motion";
import "./sections.css";

type Owner = "browser" | "gemini" | "ours";
type Phase = "hearing" | "thinking" | "speaking";

type Stop = { name: string; owner: Owner; does: string; phase: Phase; branch?: boolean };

const OWNERS: Record<Owner, string> = { browser: "Your browser", gemini: "Gemini", ours: "Our code" };

/** The path one sentence takes, in order. The tools sit beside the model: it asks, our code answers. */
const PATH: Stop[] = [
  { name: "Microphone", owner: "browser", does: "Hears you.", phase: "hearing" },
  { name: "Speech to text", owner: "gemini", does: "Turns your voice into words.", phase: "hearing" },
  {
    name: "Your words",
    owner: "ours",
    does: "Our own record of the call. Your yes is checked against it, not taken from the model.",
    phase: "hearing",
  },
  {
    name: "The model",
    owner: "gemini",
    does: "Writes the reply, and asks for a tool when it wants to act.",
    phase: "thinking",
  },
  {
    name: "Six tools",
    owner: "ours",
    does: "Check the caller, quote, prepare, send or swap, look up a payment, hand over to a person. Each can say no.",
    phase: "thinking",
    branch: true,
  },
  {
    name: "The guard",
    owner: "ours",
    does: "Reads every sentence first. A fee, price, time, balance or status that no tool gave is stopped.",
    phase: "thinking",
  },
  { name: "Text to speech", owner: "gemini", does: "Gives the reply a voice.", phase: "speaking" },
  { name: "Speaker", owner: "browser", does: "Plays it to you.", phase: "speaking" },
];

function phaseOf(state: CallState | "idle"): Phase | null {
  if (state === "hearing" || state === "thinking" || state === "speaking") return state;
  return null;
}

type Props = { callState: CallState | "idle" };

export function HowItWorks({ callState }: Props) {
  const now = phaseOf(callState);
  let shown = 0;
  const head = useReveal<HTMLDivElement>();
  const path = useReveal<HTMLDivElement>(0.25);
  const phone = usePhone();
  const [open, setOpen] = useState(false);

  return (
    <section className="band how-band" aria-labelledby="how-heading">
      <div className={`section-head reveal${head.seen ? " in" : ""}`} ref={head.ref}>
        <p className="section-tag">How it works</p>
        <h2 id="how-heading">From your voice to his, and where code decides</h2>
        <p className="lede">One sentence takes this path. Blue marks the parts our own code runs.</p>
      </div>

      {phone ? (
        <button type="button" className="more" aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? "Hide the steps" : "Show the seven steps"}
        </button>
      ) : null}
      <div hidden={phone && !open} className={`path-wrap${now ? " path-live" : ""}${path.seen ? " in" : ""}`} ref={path.ref}>
        <ol className="path">
          {PATH.map((stop) => {
            const number = stop.branch ? null : ++shown;
            return (
              <li
                key={stop.name}
                style={{ "--i": shown + (stop.branch ? 0.5 : 0) } as CSSProperties}
                className={`stop stop-${stop.owner}${stop.branch ? " stop-branch" : ""}${
                  now === stop.phase ? " stop-now" : ""
                }`}
              >
                <span className="stop-dot" aria-hidden="true">
                  {number ?? "⇅"}
                </span>
                <p className="stop-owner">{OWNERS[stop.owner]}</p>
                <h3>{stop.name}</h3>
                <p className="stop-does">{stop.does}</p>
              </li>
            );
          })}
        </ol>
        <p className="path-key" aria-hidden="true">
          <span className="key key-ours">Our code</span>
          <span className="key key-gemini">Gemini</span>
          <span className="key key-browser">Your browser</span>
          {now ? <span className="key key-now">Lit: where your call is now</span> : null}
        </p>
      </div>

      <p className="fallback">
        If Gemini can't be reached, a plain script takes the model's place. It uses the same six tools and the same
        rules, and its replies appear as text.
      </p>
    </section>
  );
}
