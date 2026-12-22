import type { Decision } from "../decisions";

const WORDS: Record<Decision["decided"], string> = {
  allowed: "Allowed",
  refused: "Refused",
  "needs a person": "Needs a person",
  stopped: "Stopped",
};

/** The newest thing our code decided, beside the call while it goes on. The whole list is at the foot of the page. */
export function LastDecision({ step, number }: { step: Decision | undefined; number: number }) {
  if (!step) {
    return (
      <p className="decided decided-none">
        <span>Our code</span> Every step he asks for shows here, and what our code answered.
      </p>
    );
  }
  return (
    <div className={`decided decided-${step.decided.replaceAll(" ", "-")}`} key={number}>
      <p>
        <strong>{WORDS[step.decided]}</strong>
        {step.decided === "stopped" ? " before you heard it" : `: ${step.asked.toLowerCase()}`}
      </p>
      {step.why ? <p className="decided-why">{step.why}</p> : null}
    </div>
  );
}
