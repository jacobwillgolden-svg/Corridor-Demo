import { useEffect, useState } from "react";
import type { Decision } from "../decisions";
import { useReducedMotion, useReveal } from "../ui/motion";
import recorded from "./example.json";
import { exampleThread, threadFrame, toTurns, type SaidLine, type SeenStep, type Step, type Turn } from "./exampleThread";
import "./sections.css";

const EXAMPLE = exampleThread(recorded);

const KINDS: { kind: Decision["decided"]; label: string }[] = [
  { kind: "allowed", label: "Allowed" },
  { kind: "refused", label: "Refused" },
  { kind: "needs a person", label: "Needs a person" },
  { kind: "stopped", label: "Stopped" },
];

function kindClass(kind: Decision["decided"]): string {
  return `kind-${kind.replaceAll(" ", "-")}`;
}

/** `maybe`: the call ended with a yes on its way. */
function Tally({ steps, maybe }: { steps: Decision[]; maybe: boolean }) {
  const moved = steps.some((step) => step.moved);
  return (
    <dl className="ledger-tally">
      {KINDS.map(({ kind, label }) => (
        <div key={kind} className={kindClass(kind)}>
          <dt>{label}</dt>
          <dd>{steps.filter((step) => step.decided === kind).length}</dd>
        </div>
      ))}
      <div className={moved ? "kind-allowed" : ""}>
        <dt>Money moved</dt>
        <dd>{moved ? "Yes, simulated" : maybe ? "Not known" : "No"}</dd>
      </div>
    </dl>
  );
}

type SaidProps = { line: SaidLine; caller: string; pending: boolean };

function SaidItem({ line, caller, pending }: SaidProps) {
  const clerk = line.role === "agent";
  return (
    <li className={`said ${clerk ? "said-clerk" : "said-caller"}${pending ? " pending" : ""}`}>
      <span className="said-who">
        {clerk ? "Clerk" : caller}
        <span className="sr-only"> said:</span>
      </span>
      <p>{line.text}</p>
      {pending && clerk ? (
        <span className="thread-typing" aria-hidden="true"><i /><i /><i /></span>
      ) : null}
    </li>
  );
}

function StepItem({ step }: { step: Step }) {
  return (
    <li className={`step ${kindClass(step.decided)}`}>
      <p className="step-head">
        <span className="step-number" aria-hidden="true">
          {String(step.number).padStart(2, "0")}
        </span>
        <span className="step-kind">
          <span className="sr-only">Step {step.number}, our code decided: </span>
          {step.decided}
        </span>
      </p>
      <p className="step-asked">{step.asked}</p>
      {step.why ? <p className="step-why">{step.why}</p> : null}
      {step.spoken ? (
        <p className="step-spoken">
          <span>Said instead</span> {step.spoken}
        </p>
      ) : null}
    </li>
  );
}

type TurnProps = { turn: Turn; index: number; example: boolean; now: boolean; through?: number };

function TurnItem({ turn, index, example, now, through }: TurnProps) {
  const { ref, seen } = useReveal<HTMLLIElement>(0.2);
  return (
    <li ref={ref} className={`ledger-turn${now ? " ledger-now" : ""}${example || seen || now ? " in" : ""}`}>
      <span className="sr-only">Turn {index + 1}.</span>
      {turn.said.length ? (
        <ul className="ledger-said">
          {turn.said.map((line, lineIndex) => (
            <SaidItem
              key={lineIndex}
              line={line}
              caller={example ? "Caller" : "You"}
              pending={through !== undefined && line.at > through}
            />
          ))}
        </ul>
      ) : (
        <p className="ledger-said ledger-none">Nothing said yet.</p>
      )}
      {turn.steps.length ? (
        <ul className="ledger-steps">
          {turn.steps.map((step) => (
            <StepItem key={step.number} step={step} />
          ))}
        </ul>
      ) : (
        <p className="ledger-steps ledger-none">{now && !example ? "No step yet." : "No step asked for."}</p>
      )}
    </li>
  );
}

type Props = { lines: SaidLine[]; decisions: SeenStep[]; maybeMoved: boolean; onCall: boolean };

export function CallLedger({ lines, decisions, maybeMoved, onCall }: Props) {
  const example = !onCall && lines.length === 0 && decisions.length === 0;
  const steps = example ? EXAMPLE.steps : decisions;
  const turns = example ? EXAMPLE.turns : toTurns(lines, steps);
  const empty = turns.length === 0;
  const reduced = useReducedMotion();
  const panel = useReveal<HTMLDivElement>(0.3);
  const [open, setOpen] = useState(false);
  const [preview, setPreview] = useState(-1);
  const [paused, setPaused] = useState(false);
  const thread = example && !open && !reduced;
  const { active, through, wait } = threadFrame(EXAMPLE, preview);
  const head = useReveal<HTMLDivElement>();

  // The example plays itself as text, a line at a time, once the panel is in view.
  useEffect(() => {
    if (!thread || !panel.seen || paused || wait === null) return;
    const timer = window.setTimeout(() => setPreview(preview + 1), wait);
    return () => window.clearTimeout(timer);
  }, [thread, panel.seen, paused, preview, wait]);

  function togglePreview() {
    if (wait === null) {
      setPreview(-1);
      setPaused(false);
    } else {
      setPaused(!paused);
    }
  }

  const mode = thread ? " recorded thread" : example ? " recorded" : empty ? " ledger-empty" : "";

  return (
    <section className="band ledger-band" id="record" aria-labelledby="may-heading">
      <div className={`section-head reveal${head.seen ? " in" : ""}`} ref={head.ref}>
        <p className="section-tag">{example ? "Example call" : "Your call"}</p>
        <h2 id="may-heading">What was said, and what code decided</h2>
        <p className="lede">
          What was said, each step the clerk asked for, and what our code answered.
        </p>
      </div>

      {example ? (
        <div className="ledger-example">
          <p>
            The words are from a call with the live model, where the caller typed. Your own call takes its place.{" "}
            <a href="#call">Go to the call</a>
          </p>
        </div>
      ) : null}

      {empty ? null : <Tally steps={steps} maybe={maybeMoved} />}

      <div ref={panel.ref} className={`ledger${mode}`} data-paused={thread && paused}>
        {example && !reduced ? (
          <div className="thread-controls">
            {thread ? <span>Turn {active + 1} of {turns.length}</span> : null}
            {thread ? (
              <button type="button" className="quiet" onClick={togglePreview}>
                {wait === null ? "Replay" : paused ? "Resume" : "Pause"}
              </button>
            ) : null}
            <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}>
              {open ? "Show one turn" : "Full transcript"}
            </button>
          </div>
        ) : null}
        <div className="ledger-columns" aria-hidden="true">
          <p>Said on the call</p>
          <p>What our code decided</p>
        </div>

        {empty ? (
          <div className="ledger-turn ledger-placeholder">
            <div className="ledger-said">
              <p className="ghost">Waiting for the first words.</p>
            </div>
            <div className="ledger-steps">
              <p className="ghost">Each step he asks for appears here: allowed, refused, needs a person, or stopped.</p>
            </div>
          </div>
        ) : (
          <ol className="ledger-turns" aria-live="off">
            {turns.map((turn, index) => (
              <TurnItem
                key={index}
                turn={turn}
                index={index}
                example={example}
                now={thread ? index === active : onCall && index === turns.length - 1}
                through={thread ? through : undefined}
              />
            ))}
          </ol>
        )}
      </div>
    </section>
  );
}
