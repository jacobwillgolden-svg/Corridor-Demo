import { decisionFromStop, decisionFromTool, type Decision } from "../decisions.ts";

export type SaidLine = { role: "caller" | "agent"; text: string; at: number };
export type SeenStep = Decision & { at: number };

export type Step = Decision & { number: number };
export type Turn = { said: SaidLine[]; steps: Step[] };

/** One turn begins with each thing the caller says. `at` is the order in which things happened. */
export function toTurns(lines: SaidLine[], steps: SeenStep[]): Turn[] {
  const turns: Turn[] = [];
  const events = [
    ...lines.map((line) => ({ at: line.at, line, step: null })),
    ...steps.map((step, index) => ({ at: step.at, line: null, step: { ...step, number: index + 1 } })),
  ].sort((a, b) => a.at - b.at);
  for (const { line, step } of events) {
    if (line?.role === "caller" || turns.length === 0) turns.push({ said: [], steps: [] });
    const turn = turns[turns.length - 1];
    if (line) turn.said.push(line);
    if (step) turn.steps.push(step);
  }
  return turns;
}

export function exampleThread(events: Record<string, unknown>[]) {
  const lines: SaidLine[] = [];
  const steps: SeenStep[] = [];
  events.forEach((event, at) => {
    const text = String(event.text ?? "");
    const last = lines.at(-1);
    if (event.type === "you") lines.push({ role: "caller", text, at });
    else if (event.type === "tool") steps.push({ ...decisionFromTool(event), at });
    else if (event.type === "stopped") steps.push({ ...decisionFromStop(text, String(event.why ?? "")), at });
    else if (last?.role === "agent") last.text += ` ${text}`;
    else lines.push({ role: "agent", text, at });
  });
  return { lines, steps, turns: toTurns(lines, steps) };
}

// The preview counts spoken lines. The ledger counts all events, including decisions.
export function threadFrame(example: ReturnType<typeof exampleThread>, line: number) {
  const through = example.lines[line]?.at ?? -1;
  const active = Math.max(0, example.turns.findLastIndex(turn => turn.said[0].at <= through));
  const next = example.lines[line + 1];
  // Pause before opening, between speakers and at the end of each pane.
  const wait = !next ? null : line < 0 ? 450 : next.role === "caller" ? 5000 : 1700;
  return { through, active, wait };
}
