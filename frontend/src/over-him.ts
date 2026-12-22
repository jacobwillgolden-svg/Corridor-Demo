/** Tells a caller who talks over him from his own voice coming back through the microphone.
 *
 * The page knows how loud he is, so it learns how much of that comes back: little with headphones, a lot on a phone,
 * whose speaker sits next to its microphone. Only what is clearly louder than that can be somebody else. */

const FRAME_SECONDS = 0.04;
const HEARD_LATE = 8; // Frames. What he says now is in the microphone up to 0.3 s later.
const LEARN = 25; // His first second on a call is only listened to.
const CLEARLY = 1.8; // About 5 dB over the most that can be his.
const SOUNDING = 0.02;
const WORTH_LEARNING = 0.15; // Under his softest sounds the room is louder than what comes back of him.
const MOST = 6;

export type HisEcho = {
  /** One 40 ms frame: how loud the microphone and his voice are. Gives what a sound must beat to be somebody else's. */
  frame: (mic: number, voice: number, somebodyElse: boolean) => number;
  /** Whether his voice can still be in the microphone. */
  lingers: () => boolean;
  /** What was taken for a caller wasn't one. */
  wrong: () => void;
};

/** `late` is how many seconds the speaker is behind: next to nothing, or up to a third of a second over Bluetooth. */
export function hisEcho(late: () => number = () => 0): HisEcho {
  const his: number[] = [];
  const shares: number[] = [];
  let share = 0;
  let heard = 0;
  let most = 0;

  const loudest = () => Math.max(0, ...his);

  return {
    frame(mic, voice, somebodyElse) {
      his.push(voice);
      while (his.length > HEARD_LATE + Math.round(late() / FRAME_SECONDS)) his.shift();
      const peak = loudest();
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
      if (!somebodyElse && mic <= limit) {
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
    lingers: () => loudest() >= SOUNDING,
    wrong() {
      share = Math.max(share, ...shares);
      most = share;
    },
  };
}
