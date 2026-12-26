import { audioContext } from "./audio";
import { Line, warmLine, type LineState } from "./line";
import { hisEcho } from "./over-him";
import { brought, line, trips } from "./ui/room";
import { voiceOut } from "./voice-out";
import { callRecord, deviceOf, type CallRecord } from "./call-record";
import { ears, type Ears } from "./listen/ears";
import { nearVoice, SOFT } from "./listen/near";
import { overHim } from "./listen/over";

export type CallState = "listening" | "hearing" | "thinking" | "speaking";

/** live: Gemini. backup: Gemini can't be used just now, so a script answers. demo: no Gemini on this server, so a script answers. */
export type Mode = "live" | "backup" | "demo";

/** over: he or the caller ended it. The others say what cut it off. */
export type Ending = "over" | "time" | "enough" | "manners" | "broke" | "line" | "start" | "denied";

/** Why he can't listen: today's free talking is used up, by everybody or by this visitor, speech to text is off, or the caller's line is
 *  too weak for sound. */
export type Closed = "site" | "visitor" | "off" | "line";

export function asClosed(value: unknown): Closed | "" {
  return value === "site" || value === "visitor" || value === "off" || value === "line" ? value : "";
}

export type CallEvents = {
  ready: (mode: Mode, quoteSeconds: number, closed: Closed | "", opens: string) => void;
  /** He can't listen any more on this call, which goes on. */
  closed: (why: Closed, opens: string) => void;
  mode: (mode: Mode) => void;
  /** Some answers are only written from here on. `back`: when Google's voice has its next day, or empty if it's only for a moment. */
  noVoice: (back: string) => void;
  /** The browser holds his voice back. Some phones do after the question about the microphone, until the next touch. */
  heldBack: (on: boolean) => void;
  /** He couldn't make out what was said. `noisy`: because it's loud around the caller. */
  lost: (noisy: boolean) => void;
  /** A yes typed while he speaks is kept until he has finished, or it wouldn't count. */
  kept: (on: boolean) => void;
  you: (text: string) => void;
  agent: (text: string) => void;
  stage: (stage: string) => void;
  tool: (event: Record<string, unknown>) => void;
  /** The caller took back what he had quoted. */
  dropped: () => void;
  stopped: (text: string, why: string) => void;
  state: (state: CallState) => void;
  turn: () => void;
  denied: (text: string) => void;
  /** The connection broke, and the call goes on when it's back. */
  line: (state: LineState) => void;
  /** `spoke`: what they have said since he spoke has gone out, and he hasn't answered it. */
  ended: (why: Ending, spoke: boolean) => void;
  /** Whether the browser is asking for the microphone, it is open, refused, or stopped in the middle. */
  mic: (mic: "asking" | "on" | "off" | "refused" | "stopped") => void;
  /** Loudness, 0 to 1, about 25 and 60 times a second. */
  micLevel: (level: number) => void;
  voiceLevel: (level: number) => void;
  /** Once, right before `ended`: how well his lines came through. */
  record: (record: CallRecord) => void;
};

export type Call = {
  sendText: (text: string) => void;
  /** Open the microphone again after it stopped. From a click. */
  micAgain: () => void;
  end: () => void;
};

const OUT_RATE = 24000;
const MIC_RATE = 16000; // As the server wants it.
const FRAME_MS = 40;
const SILENCE_FRAMES = Math.round(640 / FRAME_MS); // After a line. A pause inside one is mostly shorter.
const SILENCE_KNOWN = Math.round(520 / FRAME_MS); // The networks notice a fifth of a second later that a voice has stopped.
const START_FRAMES = 3;
const OVER_HIM_FRAMES = 4; // A moment longer when the end of his line can still be in the microphone,
const OVER_HIM_WITHIN = 6; // and words dip in the middle: "yes, send".
const KEPT_FRAMES = 42; // As long as it can take to see who spoke over him.
const MOST_ASIDES = 100; // On one call. After so many short sounds each one stops him, or a "no" could be among those that nobody writes down.
const BEFORE_FRAMES = 14; // Kept from before the caller was clearly speaking, so the first word is whole.
const BLIP_FRAMES = 2; // What a frame of sound takes back from the silence after a line, in a loud room. A word starts it afresh, a drum doesn't.
const EARLIER_FRAMES = 8; // A word over him begins before it has a pitch, and before the networks are sure of it.
const BEFORE_OVER_HIM = 3; // Less of it with his own voice in it, or "Shall I send it?" could pass for the caller's "send it".
const NOTHING_FRAMES = 6; // He stopped, and then there was nothing to hear: a cough, or his own voice.
const MORE_TO_COME = 60; // Seconds. Not all of his line is here yet, so he can't be near the end of it.
const HOLD_MS = 6_000; // No answer on who has the floor, so he goes on.
const LONGEST_FRAMES = Math.round(18_000 / FRAME_MS); // A little under the 20 seconds the server takes.
const SETTLE_MS = 400; // A phone moves the sound over when the microphone opens, and what plays meanwhile is lost.
const HELD_BACK_MS = 1_000; // He should be heard by now.
const ASK_MS = 25_000; // Nobody answered the question about the microphone, so he picks up without it.
const READY_MS = 20_000;
const PING_MS = 4_000;
const BACK_MS = 5_000;
const QUIET_MS = 4_000;
const LOST_PINGS = 3; // A dead connection can stay "open" for minutes, so the page asks.
const PULSE_MS = 500;
const STILL = 3; // Looks at a clock that doesn't move.
const NO_FRAMES_MS = 1_500;
const STOPS_MS = 400; // Some iPhones never say that the sound has stopped.
const GOES_ON_MS = 500; // After a yes. "No, wait" may be on its way.
// A yes and nothing else. "Yes, but make it 300" cuts in like any other line.
const YES_WORDS =
  "yes|yeah|yep|yup|ok|okay|sure|correct|confirm|go ahead|send it|swap it|sell it|buy it|do it|absolutely|definitely|of course|that['’]?s (?:right|correct|fine)|please do|go for it|i (?:confirm|agree)";
const A_YES = new RegExp(`^\\W*(?:${YES_WORDS})\\b(?:\\W|\\b(?:${YES_WORDS}|please|now|and|thanks|thank you)\\b)*$`, "i");
const STATES: string[] = ["listening", "hearing", "thinking", "speaking"];
const CUT_OFF: Ending[] = ["time", "enough", "manners", "broke", "line"]; // By the server. Otherwise somebody hung up.

function asMode(value: unknown): Mode {
  return value === "live" || value === "backup" ? value : "demo";
}

/** iPhones: "playback" is heard with the ring switch on silent, but the microphone only opens in "play-and-record". */
function soundFor(type: "playback" | "play-and-record") {
  const session = (navigator as { audioSession?: { type: string } }).audioSession;
  if (session) session.type = type;
}

/** The microphone's own. Beside a worklet an iPhone works his voice out on a slower thread, and it can come out torn. It does so for all
 *  sound of the same rate together, so this one has another. */
function micContext(): AudioContext {
  try {
    return new AudioContext({ sampleRate: MIC_RATE });
  } catch {
    return new AudioContext();
  }
}

/** Start a call. Call it straight from a click, or the browser may keep it silent. */
export function startCall(events: CallEvents, talk = true): Call {
  soundFor(talk ? "play-and-record" : "playback");
  const sound = audioContext();
  void sound.resume().catch(() => undefined);
  let micSound = talk ? started(micContext()) : null;
  const voice = voiceOut(sound, OUT_RATE);
  let socket: Line | null = null; // Not before the microphone is settled: a phone is silent while it asks, and he would greet nobody.

  let over = false;
  let ready = false;
  let hungUp = false;
  let leaving = false; // The line is gone, and he finishes his sentence.
  let awaitingPlayed = false;
  let saidAll = true; // Until his next line comes, it's the caller's turn, also while the server hasn't heard yet that he was heard.
  let turn: unknown; // Which one, or a late "played" would count for his next line.
  let deaf = false; // After cutting him off: what he was still saying is dropped until the server says it stopped.
  let closeMic: (() => void) | null = null;
  let ear: Ears | null = null; // The networks that tell the caller from the room.
  let micWanted = false;
  let opened: Promise<MediaStream | null> | null = null; // The microphone, asked for before he picks up.
  const echo = hisEcho(() => sound.outputLatency || 0);
  let held = false; // Somebody spoke over him: he is quiet, and keeps his place until it's known who has the floor.
  let tooLong = false; // They have been speaking for as long as one line can be. If there were no words in it, he goes on although they do.
  let holding = 0;
  let talking = false; // The caller, by the microphone.
  const record = callRecord(() => performance.now() / 1000, (line) => send({ type: "record", ...line }));
  record.record.device = deviceOf(navigator.userAgent);
  const early: string[] = []; // Typed before he picked up.
  let keptYes = "";
  let typedYes = false;
  let passing = 0;
  let waitsSince = 0; // Since when it could go out, and waits for what they may still say.
  let loudAt = -Infinity; // When the caller was last heard.
  let hisToo = false; // They began over his voice, or right after it, so the end of his own line can be in what is sent.
  let sounds = 0; // That have begun so far. The server's answer to one over him names it.
  let askedAt = 0; // When the last of them went out, until it's answered.
  let asked = 0; // Which one that was. 0 if it came after him, and then the answer is "you" or "listening".
  let allHere = false; // His greeting has come.
  let spoke = false; // They have, and he hasn't answered it yet.
  let speaking = false; // By the server: between two sentences the page has nothing to play.
  let greeted = false; // Until then it's his turn, whatever the server calls it.
  let frame = 0;
  let giveUp = 0;
  let unanswered = 0; // Counted in pings, not time: a page that was busy for a while has not lost the line.
  const pings = window.setInterval(() => {
    if (!ready) return;
    if (unanswered >= LOST_PINGS) return lineLost();
    unanswered += 1;
    send({ type: "ping" });
  }, PING_MS);

  function send(message: Record<string, unknown> | ArrayBuffer) {
    if (socket?.readyState !== WebSocket.OPEN) return;
    if (message instanceof ArrayBuffer) return socket.send(message);
    spoke ||= message.type === "speech_end";
    socket.send(JSON.stringify(message));
  }

  // The server counts a read-back as heard only after this, so it waits for the last sound.
  function sendPlayed() {
    if (!awaitingPlayed || voice.busy()) return;
    awaitingPlayed = false;
    saidAll = true;
    record.ends("all", 0, voice.holes());
    send({ type: "played", n: turn });
    sayYes();
  }
  voice.onIdle(sendPlayed);

  /** A yes from before he had finished, said, typed or tapped, unless they go on: then what they said last counts. A noise takes no tap back. */
  function sayYes() {
    window.clearTimeout(passing);
    if (!keptYes) return;
    if (talking && !hisToo && !typedYes) return forgetYes();
    const now = performance.now();
    waitsSince ||= now;
    const waited = now - waitsSince;
    if (typedYes ? askedAt && now - Math.max(askedAt, waitsSince) > HOLD_MS : waited > HOLD_MS) return forgetYes(); // A tap waits for as long as they are loud, and then for his answer.
    // What came after it may be a "no", or only a cough. The server will say. A drum is loud again and again, and never sent.
    const quiet = now - loudAt >= GOES_ON_MS || (typedYes && waited >= 2 * GOES_ON_MS);
    if (talking || askedAt || !quiet || (typedYes && waited < GOES_ON_MS)) return void (passing = window.setTimeout(sayYes, GOES_ON_MS));
    send({ type: "text", text: keptYes });
    forgetYes();
  }

  function forgetYes() {
    window.clearTimeout(passing);
    if (keptYes) events.kept(false);
    keptYes = "";
    waitsSince = 0;
  }

  function hold() {
    if (held) return;
    held = true;
    voice.hold();
  }

  function letGo() {
    held = false;
    window.clearTimeout(holding);
  }

  function carryOn() {
    if (!held || (talking && !tooLong)) return; // Talking again already: the words to come decide.
    letGo();
    record.wentOn();
    voice.carryOn();
  }

  function cutHimOff() {
    letGo();
    forgetYes();
    if (!speaking && !voice.busy() && !awaitingPlayed) return;
    record.ends("typed", voice.rest(), voice.holes());
    voice.flush();
    awaitingPlayed = false;
    deaf = true;
    send({ type: "barge_in" });
  }

  function stopMic() {
    micWanted = false;
    closeMic?.();
    closeMic = null;
    soundFor("playback");
    events.micLevel(0);
  }

  // A phone stops a page's sound for a call or an alarm, and leaves it stopped.
  const soundAgain = () => {
    if (restarting) return;
    if (sound.state === "running") heard();
    else if (!over && !document.hidden) void sound.resume().catch(() => undefined);
    if (micSound && micSound.state !== "running" && !over && !document.hidden) void micSound.resume().catch(() => undefined);
  };
  const soundChanged = () => {
    record.sound(sound.state);
    soundAgain();
  };

  /** Starts it, and again whenever the phone has stopped it. */
  function started(context: AudioContext): AudioContext {
    context.addEventListener("statechange", () => context === micSound && soundAgain());
    void context.resume().catch(() => undefined);
    return context;
  }

  // After an alarm or a locked screen an iPhone can say that the sound runs while its clock stands still. It helps to stop it and start it,
  // but only all of it at once.
  let clocks = [0, 0];
  let still = [0, 0];
  let restarting = false;
  let frameAt = 0; // The last from the microphone.
  let deafened: (() => void) | null = null; // What is open then is closed.
  const pulse = window.setInterval(() => {
    if (closeMic && performance.now() - frameAt > NO_FRAMES_MS) deafened?.();
    const [his, theirs] = [voice.busy() ? sound : null, closeMic ? micSound : null];
    still = [his, theirs].map((one, i) => (one?.state === "running" && one.currentTime === clocks[i] && !document.hidden ? still[i] + 1 : 0));
    clocks = [his, theirs].map((one) => one?.currentTime ?? -1);
    if (Math.max(...still) < STILL) return;
    still = [0, 0];
    restarting = true;
    record.stuck();
    const all = micSound ? [sound, micSound] : [sound];
    const stopped = Promise.all(all.map((one) => one.suspend().catch(() => undefined)));
    void Promise.race([stopped, new Promise((done) => window.setTimeout(done, STOPS_MS))]).then(() => {
      restarting = false;
      if (!over) for (const one of all) void one.resume().catch(() => undefined);
    });
  }, PULSE_MS);

  let heldBack = 0;
  const speaks = () => {
    if (heldBack || sound.state === "running") return;
    heldBack = window.setTimeout(() => events.heldBack(true), HELD_BACK_MS);
  };
  const heard = () => {
    if (!heldBack) return;
    window.clearTimeout(heldBack);
    heldBack = 0;
    events.heldBack(false);
  };
  sound.addEventListener("statechange", soundChanged);
  document.addEventListener("visibilitychange", soundAgain);
  document.addEventListener("pointerdown", soundAgain); // Some phones give it back only to a touch.

  // The line can be gone after a while in the background, and still look open.
  let checking = 0;
  const lineThere = () => {
    window.clearTimeout(checking);
    if (over || !ready || document.hidden) return;
    unanswered = 1;
    send({ type: "ping" });
    checking = window.setTimeout(() => unanswered && lineLost(), BACK_MS);
  };
  document.addEventListener("visibilitychange", lineThere);

  // Nobody touches the screen while talking, and a phone that locks itself ends the sound.
  let awake: WakeLockSentinel | null = null;
  const stayAwake = async () => {
    if (over || document.hidden) return;
    awake = (await navigator.wakeLock?.request("screen").catch(() => null)) ?? null;
    if (over) void awake?.release().catch(() => undefined);
  };
  document.addEventListener("visibilitychange", stayAwake);
  void stayAwake();

  function finish(why: Ending) {
    if (over) return;
    over = true;
    document.removeEventListener("visibilitychange", soundAgain);
    document.removeEventListener("pointerdown", soundAgain);
    document.removeEventListener("visibilitychange", stayAwake);
    document.removeEventListener("visibilitychange", lineThere);
    window.clearTimeout(checking);
    window.clearTimeout(holding);
    window.clearTimeout(passing);
    window.clearTimeout(heldBack);
    void awake?.release().catch(() => undefined);
    sound.removeEventListener("statechange", soundChanged);
    window.clearTimeout(giveUp);
    window.clearInterval(pings);
    window.clearInterval(pulse);
    cancelAnimationFrame(frame);
    stopMic();
    record.ends(hungUp ? "hung up" : why === "line" ? "line lost" : "over", voice.rest(), voice.holes());
    voice.flush();
    void sound.close().catch(() => undefined);
    void micSound?.close().catch(() => undefined);
    if (socket && (socket.readyState === WebSocket.OPEN || socket.readyState === WebSocket.CONNECTING)) socket.close();
    void opened?.then((stream) => stream?.getTracks().forEach((track) => track.stop()));
    events.voiceLevel(0);
    events.record(record.record);
    events.ended(why, spoke);
  }

  /** What's here of his sentence is still heard. The line can't bring any more of it. */
  function lineLost() {
    if (over || leaving) return;
    if (!voice.busy() || sound.state !== "running") return finish("line");
    leaving = true;
    stopMic();
    carryOn();
    voice.then(() => finish("line"));
    window.setTimeout(() => finish("line"), voice.rest() * 1000 + 1000);
  }

  function mouth() {
    events.voiceLevel(voice.level());
    frame = requestAnimationFrame(mouth);
  }
  mouth();

  function receive(said: Record<string, unknown>) {
    const text = String(said.text ?? "");
    switch (said.type) {
      case "ready": {
        ready = true;
        window.clearTimeout(giveUp);
        const mode = asMode(said.mode);
        events.ready(mode, Number(said.quote_seconds) || 90, said.mic ? "" : asClosed(said.closed) || "off", String(said.opens ?? ""));
        if (said.mic) void openMic();
        else {
          void opened?.then((stream) => stream?.getTracks().forEach((track) => track.stop()));
          opened = null;
          soundFor("playback");
        }
        early.splice(0).forEach((line) => send({ type: "text", text: line }));
        break;
      }
      case "mode":
        events.mode(asMode(said.mode));
        if (said.mode !== "live") {
          if (talking) forgetYes(); // The end of what they are saying is never heard. It may be a "no".
          stopMic();
          carryOn(); // Nobody is over him any more.
          events.mic("off");
        }
        break;
      case "no_voice":
        events.noVoice(String(said.back ?? ""));
        break;
      case "mic":
        stopMic();
        carryOn();
        events.mic("off");
        events.closed(asClosed(said.closed) || "off", String(said.opens ?? ""));
        break;
      case "you":
        forgetYes();
        events.you(text);
        break;
      case "lost":
        events.lost(said.noisy === true);
        break;
      case "agent":
        saidAll = spoke = false;
        if (deaf) break;
        record.begins(text.length, voice.holes());
        voice.then(() => events.agent(text));
        break;
      case "voice":
        if (deaf || !text) break;
        record.wrote(text.length);
        voice.line(text);
        break;
      case "flush":
        echo.right();
        askedAt = 0;
        letGo();
        forgetYes();
        record.ends("cut", voice.rest(), voice.holes());
        voice.flush();
        awaitingPlayed = false;
        deaf = false;
        break;
      case "carry_on":
        if (said.k === undefined || said.k === sounds) {
          if (said.nobody) echo.wrong(); // Not if they have spoken since: that sound was as loud as they are, and not as he is.
          else echo.right();
        }
        if (said.k === undefined || said.k === asked) askedAt = 0;
        if (said.forget) forgetYes(); // Something came after it. He goes on, and asks for it when he has finished.
        if (said.yes) [keptYes, typedYes] = [String(said.yes), false]; // Said over his last words, so it's passed on once he has finished.
        carryOn();
        if (!voice.busy() && !awaitingPlayed) sayYes();
        break;
      case "turn":
        if (deaf) break;
        awaitingPlayed = true;
        turn = said.n;
        allHere = true;
        getNetworks(); // All of this line is here and still to be heard, so the connection is free for a while.
        voice.then(events.turn);
        break;
      case "stage":
        events.stage(String(said.stage ?? ""));
        break;
      case "tool":
        events.tool(said);
        break;
      case "dropped":
        events.dropped();
        break;
      case "stopped":
        events.stopped(text, String(said.why ?? ""));
        break;
      case "state":
        greeted ||= said.state !== "listening";
        if (said.state === "hearing" && !talking) break; // A short sound over him, which is only written down.
        if (greeted && STATES.includes(String(said.state))) events.state(said.state as CallState);
        speaking = said.state === "speaking";
        if (said.state !== "listening") break;
        spoke = false; // It was a noise, or he has finished.
        if (!asked) askedAt = 0;
        if (sound.state !== "running") {
          // The phone stopped the sound, and the server stopped waiting for it. What's left of it isn't an answer now.
          letGo();
          record.ends("sound stopped", voice.rest(), voice.holes());
          voice.flush();
          awaitingPlayed = false;
          forgetYes();
        }
        if (!voice.busy() && !awaitingPlayed) sayYes();
        break;
      case "denied":
        events.denied(text);
        finish("denied");
        break;
      case "ended":
        finish(CUT_OFF.find((why) => why === said.why) ?? "over");
        break;
    }
  }

  function dial() {
    if (over || socket) return;
    giveUp = window.setTimeout(() => finish("start"), READY_MS);
    socket = new Line(events.line, trips(), line() !== "good", brought());
    socket.onopen = () => send({ type: "start" });
    socket.onmessage = (event) => {
      if (over) return;
      unanswered = 0;
      if (event.data instanceof ArrayBuffer) {
        const samples = new Int16Array(event.data, 0, event.data.byteLength >> 1);
        if (!deaf) {
          record.came(samples.length / OUT_RATE);
          voice.pcm(samples);
        }
        speaks();
        return;
      }
      let said: unknown;
      try {
        said = JSON.parse(String(event.data));
      } catch {
        return;
      }
      if (said && typeof said === "object") receive(said as Record<string, unknown>);
    };
    socket.onclose = () => (hungUp || !ready ? finish(hungUp ? "over" : "start") : lineLost());
  }

  function askForMic(): Promise<MediaStream> {
    soundFor("play-and-record");
    return navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
    });
  }

  async function micThenDial() {
    events.mic("asking");
    warmLine();
    const unasked = window.setTimeout(dial, ASK_MS);
    opened = (async () => askForMic())().catch(() => null);
    const stream = await opened;
    window.clearTimeout(unasked);
    if (over || socket) return;
    events.mic("off"); // Answered. It opens once he has picked up.
    if (stream) {
      void sound.resume().catch(() => undefined); // Not waited for: there may be no answer before the next touch, and he was never called.
      await new Promise((done) => window.setTimeout(done, SETTLE_MS));
    }
    dial();
  }

  if (talk) void micThenDial();
  else
    try {
      dial();
    } catch (cause) {
      finish("start");
      throw cause;
    }

  async function openMic() {
    micWanted = true;
    micSound ??= started(micContext());
    void micSound.resume().catch(() => undefined);
    let stream: MediaStream | null = null;
    try {
      const first = opened;
      stream = first ? await first : await askForMic();
      opened = null; // Asked for once. "Turn it on again" asks afresh.
      if (!stream) throw new Error("refused");
      await hear(stream).catch(async () => {
        if (!micWanted || over) return;
        void micSound?.close().catch(() => undefined);
        micSound = started(new AudioContext()); // Some browsers take a microphone only at its own rate.
        await hear(stream!);
      });
      if (closeMic) events.mic("on");
      else stream.getTracks().forEach((track) => track.stop());
    } catch {
      stream?.getTracks().forEach((track) => track.stop());
      soundFor("playback");
      if (!over && micWanted) events.mic("refused");
    }
  }

  async function hear(stream: MediaStream) {
    const own = micSound!;
    void own.resume().catch(() => undefined); // Outside a tap a phone starts it only now.
    await own.audioWorklet.addModule("/live-mic.js");
    if (micWanted && !over) closeMic = listen(stream, own);
  }

  /** They are a quarter of a megabyte. Where there's no room for that beside his voice, loudness has to do, and the next line of his is
   *  another try. */
  function getNetworks() {
    if (line() !== "poor" && socket?.hasRoom()) ear?.load();
    else record.record.networks ||= "no room on the line";
  }

  function listen(stream: MediaStream, own: AudioContext): () => void {
    const mic = new AudioWorkletNode(own, "live-mic");
    const input = own.createMediaStreamSource(stream);
    const mute = own.createGain();
    mute.gain.value = 0;
    input.connect(mic);
    mic.connect(mute);
    mute.connect(own.destination);
    record.record.mic = stream.getAudioTracks()[0]?.getSettings().sampleRate ?? own.sampleRate;

    let loudFrames = 0;
    let silentFrames = 0;
    let sentFrames = 0;
    let before: { pcm: ArrayBuffer; loud: boolean; over: boolean; his: boolean }[] = [];
    const near = nearVoice(allHere);
    let wasHim = false;
    let words = false; // Something was still to be heard once his own voice was gone.
    let asides = 0;
    let now = { level: 0, limit: 0, his: 0, sure: -1 };
    let then = now; // When he got quieter, for the record.
    const doubt = overHim((on) => {
      voice.duck(on);
      if (!on) return;
      then = now;
      echo.suspect(true);
    }, () => Math.round(((sound.outputLatency || 0) * 1000) / FRAME_MS));

    /** How many frames ago it became louder than he can be. */
    const earlier = (since: number) => {
      for (const first = since + EARLIER_FRAMES; since < first && before[before.length - since - 1]?.over; since++);
      return since;
    };

    /** One short word over him, or a scrap of his own voice. It's written down while he goes on, and a "stop" stops him. */
    const aside = (since: number) => {
      asides += 1;
      sounds += 1;
      before.slice(-(since + BEFORE_OVER_HIM)).forEach((frame) => send(frame.pcm));
      overHimEnds(awaitingPlayed ? voice.rest() : saidAll ? 0 : MORE_TO_COME, { aside: true });
    };
    const overHimEnds = (left: number, more = {}) => {
      [askedAt, asked] = [performance.now(), sounds];
      send({ type: "speech_end", left, k: sounds, ...(near.noisy() ? { noisy: true } : {}), ...(keptYes ? { kept: true } : {}), ...more });
    };

    const endOfSpeech = () => {
      if (held) overHimEnds(awaitingPlayed ? voice.left() : MORE_TO_COME);
      else if (hisToo) overHimEnds(0);
      else {
        if (keptYes) [askedAt, asked] = [performance.now(), 0];
        send({ type: "speech_end", ...(near.noisy() ? { noisy: true } : {}) });
      }
      tooLong = held && sentFrames >= LONGEST_FRAMES;
      if (held) {
        window.clearTimeout(holding);
        holding = window.setTimeout(carryOn, HOLD_MS);
      }
      talking = false;
      loudFrames = 0;
    };

    const heard = (ear = ears(({ pcm, level, his }, known) => {
      const sure = known?.sure;
      const hisTurn = voice.busy() || (speaking && !saidAll); // Between two sentences there's nothing to play, but it's still his turn.
      frameAt = performance.now();
      const limit = echo.frame(near.voice(level, sure), his, talking);
      const loud = near.frame({ level, sure, anybody: known?.anybody, talking, his: limit, lingers: echo.lingers(), over: voice.busy() && !keptYes ? new Int16Array(pcm) : undefined }); // After a yes a short "stop" mustn't pass for a breath.
      now = { level, limit, his, sure: sure ?? -1 };
      if (loud) loudAt = performance.now();
      loudFrames = loud ? loudFrames + 1 : 0;
      events.micLevel(Math.min(1, level * 4));

      if (hisTurn && !wasHim && talking) {
        // The caller was speaking before he began, so he waits. If they had just finished, that was their whole line.
        if (silentFrames < START_FRAMES) hold();
        else endOfSpeech();
      }
      wasHim = hisTurn;
      if (!talking) {
        // Nothing is sent until the caller speaks: not the silence, and not his own voice from the speakers.
        before.push({ pcm, loud, over: level > Math.max(limit, SOFT), his: !loud && echo.lingers() });
        if (before.length > KEPT_FRAMES) before.shift();
        const overHis = (hisTurn || echo.lingers()) && !held; // His voice can be in it.
        let since = loudFrames; // How many frames ago they began,
        let began = 0; // also when he was still speaking.
        if (hisTurn && !held) {
          const found = doubt.frame(loud, near.still() && echo.remains(), echo.there());
          if (found.is === "unsure") loudAt = performance.now();
          if (found.is === "nobody" || found.is === "unsure") return;
          since = earlier(found.since);
          echo.suspect(false, found.is === "caller");
          const was = found.is === "scrap" && asides < MOST_ASIDES ? "scrap" : "caller";
          record.stops({ was, ...then, took: (since * FRAME_MS) / 1000 }, voice.rest());
          if (was === "scrap") return aside(since);
          hold();
        } else if ((began = doubt.forget())) {
          echo.suspect(false, true); // He has finished, and it's their turn from where they began.
          since = earlier(began);
        } else {
          const lately = before.slice(-OVER_HIM_WITHIN);
          if (overHis ? !loud || lately.filter((frame) => frame.loud).length < OVER_HIM_FRAMES : loudFrames < START_FRAMES) return;
          if (overHis) since = earlier(lately.length - lately.findIndex((frame) => frame.loud));
        }
        window.clearTimeout(holding); // They go on before it's known what they said first.
        talking = true;
        sounds += 1;
        words = false;
        silentFrames = 0;
        hisToo = overHis || began > 0;
        const lastHis = before.slice(0, Math.max(0, before.length - since)).findLastIndex((frame) => frame.his);
        const first = before.slice(Math.max(0, lastHis + 1 - (hisToo ? BEFORE_OVER_HIM : 0), hisToo ? 0 : before.length - BEFORE_FRAMES));
        sentFrames = first.length;
        first.forEach((frame) => send(frame.pcm));
        before = [];
        return;
      }
      send(pcm);
      sentFrames += 1;
      if (held && echo.lingers()) silentFrames = 0;
      else if (!loud) silentFrames += 1;
      else silentFrames = near.noisy() ? Math.max(0, silentFrames - BLIP_FRAMES) : 0;
      if (loud && !echo.lingers()) words = true;
      const enough = held && !words ? NOTHING_FRAMES : known ? SILENCE_KNOWN : SILENCE_FRAMES;
      if (silentFrames >= enough || sentFrames >= LONGEST_FRAMES) endOfSpeech();
    }, (state) => record.networks(state)));
    if (allHere) getNetworks(); // Turned on again in the middle of a call.
    frameAt = performance.now();
    deafened = () => {
      if (doubt.forget()) echo.suspect(false);
      if (talking) endOfSpeech();
    };
    // How loud he was in the very moment of the frame. A page that is busy gets its frames late, and then all at once.
    const apart: number[] = []; // How far the two sounds' clocks are apart. A message can be late, but never early.
    mic.port.onmessage = ({ data: { pcm, level, at } }: MessageEvent<{ pcm: ArrayBuffer; level: number; at: number }>) => {
      apart.push(sound.currentTime - at);
      if (apart.length > 50) apart.shift();
      heard.hear({ pcm, level, his: voice.levelAt(at + Math.min(...apart)) });
    };
    // Unplugged, taken back in the browser's settings, or muted by the phone for a call of its own.
    const gone = () => {
      if (over || !closeMic) return;
      if (talking) endOfSpeech(); // What was said so far still gets its answer.
      stopMic();
      events.mic("stopped");
    };
    const track = stream.getAudioTracks()[0];
    let quiet = 0;
    track?.addEventListener("ended", gone);
    track?.addEventListener("mute", () => (quiet = window.setTimeout(gone, QUIET_MS)));
    track?.addEventListener("unmute", () => window.clearTimeout(quiet));

    return () => {
      talking = false;
      if (doubt.forget()) echo.suspect(false);
      window.clearTimeout(quiet);
      mic.port.onmessage = null;
      heard.close();
      input.disconnect();
      mic.disconnect();
      mute.disconnect();
      stream.getTracks().forEach((track) => track.stop());
    };
  }

  return {
    micAgain: () => {
      if (!over && ready && !closeMic) void openMic();
    },
    sendText: (text) => {
      if (!ready) {
        early.push(text);
        return;
      }
      if (A_YES.test(text) && sound.state === "running" && (speaking || voice.busy() || awaitingPlayed)) {
        [keptYes, typedYes] = [text, true];
        events.kept(true);
        return;
      }
      cutHimOff();
      send({ type: "text", text });
    },
    end: () => {
      hungUp = true;
      record.ends("hung up", voice.rest(), voice.holes()); // The server hears nothing more after the next word.
      send({ type: "hangup" });
      finish("over");
    },
  };
}
