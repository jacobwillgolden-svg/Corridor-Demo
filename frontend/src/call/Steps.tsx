const STEPS = ["Who's calling", "Price", "Your yes", "Done"];
const AT: Record<string, number> = {
  greeting: 0, verification: 0, verified: 1, quoting: 1, readback: 2, awaiting_yes: 2, confirmed: 3,
};

/** How far the call has come. Looking up a payment, or a call handed to a person, leaves it where it was. */
export function stepOf(stage: string, before: number): number {
  return AT[stage] ?? before;
}

export function Steps({ at }: { at: number }) {
  return (
    <ol className="steps">
      {STEPS.map((name, i) => (
        <li key={name} className={i < at || at === 3 ? "done" : i === at ? "now" : ""} aria-current={i === at ? "step" : undefined}>
          {name}
        </li>
      ))}
    </ol>
  );
}
