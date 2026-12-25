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

let call: Promise<Call> | null = null;
let waits: (() => void) | null = null; // The page, for a call it may take over.
let ended = false;
let to: CallEvents | null = null;
const kept: [keyof CallEvents, unknown[]][] = [];

const tell = (name: keyof CallEvents, given: unknown[]) => (to![name] as (...given: unknown[]) => void)(...given);

/** `sound` and `line` were made in the tap. `words` and `end` are the card's. */
export function begin(sound: AudioContext, line: WebSocket, words: HTMLElement, end: HTMLElement) {
  bringLine(line);
  const events = new Proxy({} as CallEvents, {
    get: (_, name: keyof CallEvents) => (...given: unknown[]) => {
      if (to) return tell(name, given);
      if (name === "micLevel" || name === "voiceLevel") return; // Many times a second, and only for the picture.
      kept.push([name, given]);
      if (name === "mic") words.textContent = given[0] === "asking" ? "Allow the microphone, and he picks up." : "Calling the desk…";
      if (name === "agent" || name === "denied") words.textContent = String(given[0]);
      if (name === "ended") ended = true;
    },
  });
  call = Promise.race([firstHours, new Promise<null>((done) => window.setTimeout(done, HOURS_MS, null))]).then((found) => {
    bringSound(sound);
    return startCall(events, !found?.closed);
  });
  end.onclick = () => void call?.then((one) => one.end());
  waits?.();
}

/** Runs `act` once if there is a call to take over, now or in a moment. */
export function whenCalled(act: () => void) {
  if (call) act();
  else waits = act;
}

/** The call that was started before the page was up, or a new one. `events` hears of all that happened on it, from its start. */
export function callDesk(events: CallEvents, talk: boolean): Call {
  const one = call;
  if (!one) return startCall(events, talk);
  call = waits = null;
  const typed: string[] = [];
  let real: Call | null = null;
  void one.then((started) => {
    real = started;
    to = events;
    for (const [name, given] of kept.splice(0)) tell(name, given);
    if (!ended) typed.splice(0).forEach(started.sendText);
  });
  return {
    sendText: (text) => (real ? real.sendText(text) : void typed.push(text)),
    micAgain: () => real?.micAgain(),
    end: () => void one.then((started) => started.end()),
  };
}
