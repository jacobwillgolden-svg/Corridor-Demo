/** Something is heard while he speaks. It may be the caller. It may also be a scrap of his own voice, which no phone takes out of the
 * microphone all the time, or a chair.
 *
 * So he doesn't stop at once, he only gets quieter. His own voice in the microphone gets quieter with him. The caller's doesn't, and
 * then he stops, half a second after they began. One short word is over by then. It's still written down, and "stop" stops him.
 *
 * Nothing they say may be torn in two: "Send two" and "fifty dollars". So a sound that is still going on after that half second is the
 * caller's, and so is one that he finishes under. After a single "no" he waits a moment longer, for a "wait" may follow. */

const BEGINS = 4; // Loud frames out of SPAN. Words dip in the middle: "yes, send".
const SPAN = 6;
const GOES_ON = 3; // The same once he is quieter, and it's the caller.
const MOST = 12; // Frames, and more if the speaker is late. Then it was a scrap,
const PAUSE = 13; // unless it was there a moment ago. It's as long as a pause inside a line can be (SILENCE_KNOWN in live.ts).

export type Over = {
  /** One frame of 40 ms: whether it's louder than he can be, whether somebody goes on speaking in it, however loud he may be, and whether
   *  the sound that was heard can still be heard at all. `since`: how many frames ago it began. */
  frame: (loud: boolean, still?: boolean, there?: boolean) => { is: "nobody" | "unsure" | "caller" | "scrap"; since: number };
  /** He has finished, or was stopped. Gives how many frames ago a sound began that he was still in doubt about, or 0. */
  forget: () => number;
};

/** `unsure` is called when he should get quieter, and again when that's over. `late` is how many frames the speaker is behind. */
export function overHim(unsure: (on: boolean) => void, late: () => number = () => 0): Over {
  let recent: boolean[] = [];
  let doubt = 0; // Frames since he got quieter.
  let since = 0;
  let gone = 0; // Frames since it was last heard.

  const forget = () => {
    const open = doubt ? since + 1 : 0;
    if (doubt) unsure(false);
    recent = [];
    doubt = 0;
    return open;
  };

  return {
    frame(loud, still = false, there = false) {
      if (!doubt) {
        recent.push(loud);
        if (recent.length > SPAN) recent.shift();
        if (!loud || recent.filter(Boolean).length < BEGINS) return { is: "nobody", since: 0 };
        since = recent.length - recent.indexOf(true);
        doubt = 1;
        recent = [];
        gone = 0;
        unsure(true);
        return { is: "unsure", since };
      }
      doubt += 1;
      since += 1;
      recent.push(loud);
      if (recent.length > SPAN) recent.shift();
      gone = there || loud ? 0 : gone + 1;
      const over = doubt >= MOST + late();
      const is = recent.filter(Boolean).length >= GOES_ON || (over && still) ? "caller" : over && (gone >= PAUSE || doubt >= MOST + PAUSE + late()) ? "scrap" : "unsure";
      if (is !== "unsure") forget();
      return { is, since };
    },
    forget,
  };
}
