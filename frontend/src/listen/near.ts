/** Whether the caller speaks in a frame, and whether it's loud around them. */

export type Frame = {
  /** How loud the voices are, on the page's scale: 0.035 is a quiet voice, 1 is shouting. */
  level: number;
  /** From the networks: how sure they are that the caller speaks, and that anybody does. Not there yet, or not on this phone: undefined. */
  sure?: number;
  anybody?: number;
  /** They were speaking in the frame before. */
  talking: boolean;
  /** What a sound must beat to be somebody other than the clerk. 0 while he is quiet. */
  his: number;
  /** His voice can still be in the microphone. */
  lingers: boolean;
  /** The frame itself, while he can be heard. Then a breath into the microphone mustn't stop him. */
  over?: Int16Array;
};

export type Near = {
  frame: (frame: Frame) => boolean;
  /** Whether somebody speaks in the last frame, however loud the clerk may be. */
  still: () => boolean;
  /** How loud the voice in it is, without the room. A song isn't the clerk's own voice coming back, or nobody could interrupt him. */
  voice: (level: number, sure?: number) => number;
  /** It isn't much quieter around them than they are, in what they said last. Then a word can be somebody else's. */
  noisy: () => boolean;
};

const BEGINS = 0.4;
const GOES_ON = 0.35; // A word that has begun is still one when it gets quiet.
const ANYBODY = 0.5;
const STILL = 0.5;
export const SOFT = 0.035; // A quiet voice.
const SOFTEST = 0.012; // Under this nobody can be understood anyway.
const FAINT = 0.25; // Of how loud they are. Whoever goes on talking 12 decibels under that is somebody else, further away.
const NOISY = 5; // Less than 14 decibels between them and the room,
const SILENCE = 0.02; // unless it's a low voice in a quiet room.
const MAYBE_A_WORD = 8; // Frames. A word begins softly, and that isn't the room.
const PITCH = 0.55; // How much one swing of a voice is like the next.
const PITCHED = 2; // Of the last six frames. Some voices have it in every other one only, and a breath hardly ever.
const LATELY = 75; // Three seconds of frames. In a quiet room there's silence between the words, and in a song there's none.
const FIRST_FRAMES = 10; // The clerk hasn't greeted anybody yet, so what there is to hear is the room. A song used to open the caller's turn.

/** Whether a frame has a pitch, as a voice has. A breath, a rubbing cable or a chair has none. */
export function voiced(frame: Int16Array): boolean {
  const some = Float32Array.from({ length: (frame.length >> 1) - 1 }, (_, i) => (frame[2 * i + 2] + frame[2 * i + 3] - frame[2 * i] - frame[2 * i + 1]) / 65536);
  const alike = (lag: number) => {
    let both = 0;
    let one = 1e-9;
    let other = 1e-9;
    for (let i = lag; i < some.length; i++) {
      both += some[i] * some[i - lag];
      one += some[i] * some[i];
      other += some[i - lag] * some[i - lag];
    }
    return both / Math.sqrt(one * other);
  };
  for (let lag = 20; lag <= 110; lag++) if (alike(lag) > PITCH) return true; // 73 to 400 Hz, at 8000 samples a second.
  return false;
}

/** `later`: the call is on already, so the first thing to be heard needn't be the room. */
export function nearVoice(later = false): Near {
  let noise = 0.02; // How loud the room is, for as long as there is only loudness to go by.
  let room = 0; // How loud it is while they are quiet,
  let theirs = 0; // and how loud they are.
  const lately: number[] = []; // What isn't theirs, unless a word comes right after it.
  let frames = later ? FIRST_FRAMES : 0;
  let still = false;
  let pitches: boolean[] = [];
  let calm = true; // It was quiet around them when they began. Then whoever goes on speaking is the caller, a metre away too.
  const levels: number[] = [];
  /** Whether it was quiet for a quarter of the time lately. */
  const quiet = () => levels.filter((level) => level < SILENCE).length > levels.length / 4;
  const without = (level: number) => Math.sqrt(Math.max(0, level * level - room * room));

  return {
    still: () => still,
    voice: (level, sure) => (sure === undefined || sure > GOES_ON ? without(level) : 0),
    frame({ level, sure, anybody = 0, talking, his, lingers, over }) {
      levels.push(level);
      if (levels.length > LATELY) levels.shift();
      if (!talking) calm = quiet();
      if (lingers) frames = FIRST_FRAMES; // He has begun, and what comes after him can be the caller's answer.
      const beatsHim = his === 0 || without(level) > his;
      let near: boolean;
      let loud = false;
      if (frames < FIRST_FRAMES && !lingers) {
        frames += 1;
        noise = Math.max(noise, noise + (level - noise) / frames);
        near = false;
      } else if (sure !== undefined) {
        near = (talking ? sure > GOES_ON : sure > BEGINS && level > SOFTEST) && beatsHim;
        // In a quiet room a voice is the caller's, a metre away too.
        near ||= anybody > ANYBODY && level > (talking ? FAINT * theirs : SOFT) && !over && !lingers && (calm || quiet());
        still = sure > STILL;
      } else {
        pitches = over ? [...pitches.slice(-5), voiced(over)] : [];
        const voice = !over || pitches.filter(Boolean).length >= PITCHED;
        still = voice && level > Math.max(0.035, noise * 3.2);
        // Less is enough to go on speaking than to begin: a sentence gets quieter towards its end.
        loud = level > Math.max(talking ? 0.025 : 0.035, noise * (talking ? 2 : 3.2));
        near = voice && loud && beatsHim;
      }
      // Neither his voice nor the caller's is the room's noise. The "s" that a word begins with has no pitch, and is theirs too.
      if (!lingers) noise += (level - noise) * (near || loud || talking ? 0.005 : 0.05);
      if (near || lingers) lately.length = 0;
      else if (lately.push(level) > MAYBE_A_WORD) {
        const past = lately.shift()!;
        room += (past - room) * (past > room ? 0.1 : 0.03);
      }
      if (near) theirs = talking ? theirs + (level - theirs) * (level > theirs ? 0.3 : 0.03) : level;
      return near;
    },
    noisy: () => room > SILENCE && theirs < room * NOISY,
  };
}
