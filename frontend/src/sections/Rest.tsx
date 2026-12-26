import type { CallState } from "../live";
import { CallLedger } from "./CallLedger";
import type { SaidLine, SeenStep } from "./exampleThread";
import { Footer } from "./Footer";
import { HowItWorks } from "./HowItWorks";
import { Regulators } from "./Regulators";
import { Rule } from "./Rule";
import { Slips } from "./Slips";

export type RestProps = { lines: SaidLine[]; decisions: SeenStep[]; maybeMoved: boolean; onCall: boolean; callState: CallState | "idle"; onTry: (text: string) => void };

/** The page below the call. It is a file of its own, which Below.tsx fetches. */
export function Rest({ lines, decisions, maybeMoved, onCall, callState, onTry }: RestProps) {
  return (
    <>
      <Slips onTry={onTry} />
      <Rule />
      <HowItWorks callState={callState} />
      <Regulators />
      <CallLedger lines={lines} decisions={decisions} maybeMoved={maybeMoved} onCall={onCall} />
      <Footer />
    </>
  );
}
