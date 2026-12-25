import { bringSound } from "./audio";
import { bringLine } from "./line";
import { asClosed, startCall, type Call, type CallEvents, type Closed } from "./live";

/** A call that is started before the page around it is here. What happens on it is kept, and handed over as soon as there is
 *  something to show it. Until then his words stand on a small card (index.html). */

export type Hours = { closed: Closed | ""; opens: string };

/** Whether he can listen to this visitor now. Not known, the call itself finds out. */
export async function askHours(asked?: Promise<Response>): Promise<Hours | null> {
  try {
    const found = (await (await (asked ?? fetch("/api/hours"))).json()) as Record<string, unknown>;
    return { closed: asClosed(found.why), opens: String(found.opens ?? "") };
  } catch {
    return null;
  }
}
export const firstHours = askHours(globalThis.window?.hours);
const HOURS_MS = 800; // Longer than this isn't waited for.

type Early = { call: Promise<Call>; events: CallEvents | null; kept: [keyof CallEvents, unknown[]][] };
let early: Early | null = null;
let waits: (() => void) | null = null; // The page, for a call it may take over.

const tell = (to: CallEvents, name: keyof CallEvents, given: unknown[]) => (to[name] as (...given: unknown[]) => void)(...given);

/** `sound` and `line` were made in the tap. `words` and `end` are the card's. `done`: the call is over and the page still isn't up. */
export function begin(sound: AudioContext, line: WebSocket, words: HTMLElement, end: HTMLElement, done: (why: string) => void) {
  bringLine(line);
  let refused = "";
  const events = new Proxy({} as CallEvents, {
    get: (_, name: keyof CallEvents) => (...given: unknown[]) => {
      if (one.events) return tell(one.events, name, given);
      if (name === "micLevel" || name === "voiceLevel") return; // Many times a second, and only for the picture.
      one.kept.push([name, given]);
      if (name === "mic") words.textContent = given[0] === "asking" ? "Allow the microphone, and he picks up." : "Calling the desk…";
      if (name === "agent" || name === "denied") words.textContent = String(given[0]);
      if (name === "denied") refused = String(given[0]);
      if (name !== "ended") return;
      early = null;
      done(refused || (given[0] === "over" ? "" : "The line dropped. Check your connection, then start a call again."));
    },
  });
  const call = Promise.race([firstHours, new Promise<null>((done) => window.setTimeout(done, HOURS_MS, null))]).then((found) => {
    bringSound(sound);
    return startCall(events, !found?.closed);
  });
  const one: Early = { call, events: null, kept: [] };
  early = one;
  end.onclick = () => void call.then((started) => started.end());
  waits?.();
}

/** Runs `act` once if there is a call to take over, now or in a moment. */
export function whenCalled(act: () => void) {
  if (early) act();
  else waits = act;
}

/** The call that was started before the page was up, or a new one. `events` hears of all that happened on it, from its start. */
export function callDesk(events: CallEvents, talk: boolean): Call {
  const one = early;
  if (!one) return startCall(events, talk);
  early = waits = null;
  const typed: string[] = [];
  let real: Call | null = null;
  void one.call.then((started) => {
    real = started;
    one.events = events;
    for (const [name, given] of one.kept.splice(0)) tell(events, name, given);
    typed.splice(0).forEach(started.sendText);
  });
  return {
    sendText: (text) => (real ? real.sendText(text) : void typed.push(text)),
    micAgain: () => real?.micAgain(),
    end: () => void one.call.then((started) => started.end()),
  };
}
