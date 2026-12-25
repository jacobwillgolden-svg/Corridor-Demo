/** Whether the caller speaks in a frame, and whether it's loud around them. */

export type Frame = {
  /** How loud the voices are, on the page's scale: 0.035 is a quiet voice, 1 is shouting. */
  level: number;
  /** From the networks: how sure they are that the caller speaks. Not there yet, or not on this phone: undefined. */
  sure?: number;
  /** They were speaking in the frame before. */
  talking: boolean;
  /** What a sound must beat to be somebody other than the clerk. 0 while he is quiet. */
  his: number;
  /** His voice can still be in the microphone. */
  lingers: boolean;
  /** The frame itself, while he speaks. Then a breath into the microphone mustn't stop him. */
  over?: Int16Array;
};

export type Near = {
  frame: (frame: Frame) => boolean;
  /** How loud the voice in it is, without the room. A song isn't the clerk's own voice coming back, or nobody could interrupt him. */
  voice: (level: number, sure?: number) => number;
  /** It isn't much quieter around them than they are, in what they said last. Then a word can be somebody else's. */
  noisy: () => boolean;
};

const BEGINS = 0.4;
const GOES_ON = 0.2; // A word that has begun is still one when it gets quiet.
const SOFTEST = 0.012; // Under this nobody can be understood anyway.
const NOISY = 5; // Less than 14 decibels between them and the room,
const SILENCE = 0.02; // unless it's a low voice in a quiet room.
const MAYBE_A_WORD = 8; // Frames. A word begins softly, and that isn't the room.
const PITCH = 0.55; // How much one swing of a voice is like the next.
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

export function nearVoice(): Near {
  let noise = 0.02; // How loud the room is, for as long as there is only loudness to go by.
  let room = 0; // How loud it is while they are quiet,
  let theirs = 0; // and how loud they are.
  const lately: number[] = []; // What isn't theirs, unless a word comes right after it.
  let frames = 0;
  const without = (level: number) => Math.sqrt(Math.max(0, level * level - room * room));

  return {
    voice: (level, sure) => (sure === undefined || sure > GOES_ON ? without(level) : 0),
    frame({ level, sure, talking, his, lingers, over }) {
      const beatsHim = his === 0 || without(level) > his;
      let near: boolean;
      if (frames < FIRST_FRAMES && !lingers) {
        frames += 1;
        noise = Math.max(noise, noise + (level - noise) / frames);
        near = false;
      } else if (sure !== undefined) near = sure > (talking ? GOES_ON : BEGINS) && level > SOFTEST && beatsHim;
      // Less is enough to go on speaking than to begin: a sentence gets quieter towards its end.
      else near = level > Math.max(talking ? 0.025 : 0.035, noise * (talking ? 2 : 3.2)) && beatsHim && (!over || voiced(over));
      // Neither his voice nor the caller's is the room's noise.
      if (!lingers) noise += (level - noise) * (near || talking ? 0.005 : 0.05);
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
