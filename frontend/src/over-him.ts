/** Tells a caller who talks over him from his own voice coming back through the microphone.
 *
 * The page knows how loud he is, so it learns how much of that comes back: little with headphones, a lot on a phone,
 * whose speaker sits next to its microphone. Only what is clearly louder than that can be somebody else. */

const FRAME_SECONDS = 0.04;
const HEARD_LATE = 8; // Frames. What he says now is in the microphone up to 0.3 s later,
const MOSTLY_LATE = 5; // and mostly sooner.
const LEARN = 25; // His first second on a call is only listened to.
const CLEARLY = 1.8; // About 5 dB over the most that can be his.
const SOUNDING = 0.02;
const WORTH_LEARNING = 0.15; // Under his softest sounds the room is louder than what comes back of him.
const MOST = 6;
const ON_TRIAL = 25; // Frames until the server has said what a sound was.
const BEGAN = 6; // Frames that are compared: how loud a sound in doubt was when it began,
const REMAINS = 5; // and how loud it is now.
const FADES = 1.5; // He gets quieter by 14 dB, which is five times. But nobody says a whole sentence as loud as its first word.
const THERE = 0.25; // Of how loud it was when it began. His own voice is under that as soon as he is quieter.

export type HisEcho = {
  /** One 40 ms frame: how loud the microphone and his voice are. Gives what a sound must beat to be somebody else's. */
  frame: (mic: number, voice: number, somebodyElse: boolean) => number;
  /** Whether his voice can still be in the microphone. */
  lingers: () => boolean;
  /** Something is heard over him, and he gets quieter (`on`). From here on it counts as his own voice, and somebody else must be louder
   * than that would now be. Afterwards: whether it was somebody else. */
  suspect: (on: boolean, caller?: boolean) => void;
  /** Whether what is in doubt is as loud as it was, though he got quieter. His own voice in the microphone fades with him, and it's no louder
   * than it has always been. */
  remains: () => boolean;
  /** Whether it could be heard in this frame, however loud he was. */
  there: () => boolean;
  /** The server has listened to that sound, and it was somebody. */
  right: () => void;
  /** What was taken for a caller wasn't one. It was he, and he can be that loud again. */
  wrong: () => void;
};

/** `late` is how many seconds the speaker is behind: next to nothing, or up to a third of a second over Bluetooth. */
export function hisEcho(late: () => number = () => 0): HisEcho {
  const his: number[] = [];
  const shares: number[] = [];
  let share = 0;
  let heard = 0;
  let most = 0;
  let quieter = false;
  let before = 0; // The share, before a sound that may have been his own.
  let raised = 0; // The share, if that sound was his own.
  let trial = 0;
  let began = 0; // How loud the microphone was for how loud he was, when the sound began,
  let first = 0; // and how loud it was in itself.
  const lately: { mic: number; voice: number }[] = [];

  const loudest = () => Math.max(0, ...(quieter ? his.slice(HEARD_LATE - MOSTLY_LATE) : his));
  /** The loudest frame counts, so that the gap in "no, wait" doesn't make them quieter. */
  const forHim = (some: typeof lately) => Math.max(...some.map(({ mic }) => mic)) / Math.max(0.001, ...some.map(({ voice }) => voice));

  return {
    frame(mic, voice, somebodyElse) {
      his.push(voice);
      while (his.length > HEARD_LATE + Math.round(late() / FRAME_SECONDS)) his.shift();
      if (trial && --trial === 0) share = most = before; // Nobody has said that it was his.
      const peak = loudest();
      lately.push({ mic, voice: peak });
      if (lately.length > BEGAN) lately.shift();
      if (peak < SOUNDING) return 0;
      const limit = share * peak * CLEARLY;
      if (peak < WORTH_LEARNING) return heard < LEARN ? Infinity : limit;
      const now = Math.min(MOST, mic / peak);
      shares.push(now);
      if (shares.length > HEARD_LATE) shares.shift();
      if (heard < LEARN) {
        heard += 1;
        share = Math.max(share, now);
        return Infinity;
      }
      if (!somebodyElse && !trial && mic <= limit) {
        // Up at once, when he is turned up. Down slowly: a second in which he paused says little.
        heard += 1;
        most = Math.max(most, now);
        if (heard % LEARN === 0) {
          share = most > share ? most : share + (most - share) * 0.3;
          most = 0;
        }
      }
      return limit;
    },
    lingers: () => Math.max(0, ...his) >= SOUNDING,
    suspect(on, caller = false) {
      quieter = on;
      if (on) {
        if (!trial) before = share;
        trial = 0;
        share = raised = Math.max(share, ...shares);
        began = lately.some(({ voice }) => voice >= SOUNDING) ? forHim(lately) : 0; // If he was silent, it wasn't he.
        first = Math.max(...lately.map(({ mic }) => mic));
      } else if (caller) {
        // What was louder than him just now was the caller. As his own voice it would shut them out the next time.
        share = most = before;
        shares.length = 0;
      } else trial = ON_TRIAL;
    },
    remains: () => forHim(lately.slice(-REMAINS)) > Math.max(began * FADES, before * CLEARLY),
    there: () => (lately.at(-1)?.mic ?? 0) > first * THERE,
    right() {
      if (trial) share = most = before;
      trial = raised = 0;
    },
    wrong() {
      share = most = Math.max(share, raised, ...shares);
      trial = raised = 0;
    },
  };
}
