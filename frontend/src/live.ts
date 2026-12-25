import { audioContext } from "./audio";
import { ears, type Ears } from "./listen/ears";
import { nearVoice } from "./listen/near";
import { hisEcho } from "./over-him";
import { voiceOut } from "./voice-out";

export type CallState = "listening" | "hearing" | "thinking" | "speaking";

/** live: Gemini. backup: Gemini can't be used just now, so a script answers. demo: no Gemini on this server, so a script answers. */
export type Mode = "live" | "backup" | "demo";

/** over: he or the caller ended it. The others say what cut it off. */
export type Ending = "over" | "time" | "enough" | "manners" | "broke" | "line" | "start" | "denied";

/** Why he can't listen: today's free talking is used up, by everybody or by this visitor, or speech to text is off. */
export type Closed = "site" | "visitor" | "off";

export function asClosed(value: unknown): Closed | "" {
  return value === "site" || value === "visitor" || value === "off" ? value : "";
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
  ended: (why: Ending) => void;
  /** Whether the browser is asking for the microphone, it is open, refused, or stopped in the middle. */
  mic: (mic: "asking" | "on" | "off" | "refused" | "stopped") => void;
  /** Loudness, 0 to 1, about 25 and 60 times a second. */
  micLevel: (level: number) => void;
  voiceLevel: (level: number) => void;
};

export type Call = {
  sendText: (text: string) => void;
  /** Open the microphone again after it stopped. From a click. */
  micAgain: () => void;
  end: () => void;
};

const OUT_RATE = 24000;
const FRAME_MS = 40;
const SILENCE_FRAMES = Math.round(600 / FRAME_MS);
const START_FRAMES = 3;
const OVER_HIM_FRAMES = 4; // A moment longer over his voice. Then he stops, and the words decide whether he goes on.
const OVER_HIM_WITHIN = 6; // Words dip in the middle: "yes, send".
const BEFORE_FRAMES = 14; // Kept from before the caller was clearly speaking, so the first word is whole.
const BLIP_FRAMES = 2; // What a frame of sound takes back from the silence after a line, in a loud room. A word starts it afresh, a drum doesn't.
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
// A yes and nothing else. "Yes, but make it 300" cuts in like any other line.
const YES_WORDS = "yes|yeah|yep|yup|ok|okay|sure|correct|confirm|go ahead|send it|swap it|do it|absolutely";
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

/** Start a call. Call it straight from a click, or the browser may keep it silent. */
export function startCall(events: CallEvents, talk = true): Call {
  soundFor(talk ? "play-and-record" : "playback");
  const sound = audioContext();
  void sound.resume().catch(() => undefined);
  const voice = voiceOut(sound, OUT_RATE);
  let socket: WebSocket | null = null; // Not before the microphone is settled: a phone is silent while it asks, and he would greet nobody.

  let over = false;
  let ready = false;
  let hungUp = false;
  let awaitingPlayed = false;
  let deaf = false; // After cutting him off: what he was still saying is dropped until the server says it stopped.
  let closeMic: (() => void) | null = null;
  let ear: Ears | null = null; // The networks that tell the caller from the room.
  let micWanted = false;
  let opened: Promise<MediaStream | null> | null = null; // The microphone, asked for before he picks up.
  const echo = hisEcho(() => sound.outputLatency || 0);
  let held = false; // Somebody spoke over him: he is quiet, and keeps his place until it's known who has the floor.
  let holding = 0;
  let talking = false; // The caller, by the microphone.
  const early: string[] = []; // Typed before he picked up.
  let keptYes = "";
  let speaking = false; // By the server: between two sentences the page has nothing to play.
  let greeted = false; // Until then it's his turn, whatever the server calls it.
  let frame = 0;
  let giveUp = 0;
  let unanswered = 0; // Counted in pings, not time: a page that was busy for a while has not lost the line.
  const pings = window.setInterval(() => {
    if (!ready) return;
    if (unanswered >= LOST_PINGS) return finish("line");
    unanswered += 1;
    send({ type: "ping" });
  }, PING_MS);

  function send(message: Record<string, unknown> | ArrayBuffer) {
    if (socket?.readyState !== WebSocket.OPEN) return;
    socket.send(message instanceof ArrayBuffer ? message : JSON.stringify(message));
  }

  // The server counts a read-back as heard only after this, so it waits for the last sound.
  function sendPlayed() {
    if (!awaitingPlayed || voice.busy()) return;
    awaitingPlayed = false;
    send({ type: "played" });
    sayYes();
  }
  voice.onIdle(sendPlayed);

  function sayYes() {
    if (!keptYes) return;
    send({ type: "text", text: keptYes });
    keptYes = "";
    events.kept(false);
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
    if (!held || talking) return; // Talking again already: the words to come decide.
    letGo();
    voice.carryOn();
  }

  function cutHimOff() {
    letGo();
    if (keptYes) events.kept(false);
    keptYes = "";
    if (!speaking && !voice.busy() && !awaitingPlayed) return;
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
    if (sound.state === "running") heard();
    else if (!over && !document.hidden) void sound.resume().catch(() => undefined);
  };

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
  sound.addEventListener("statechange", soundAgain);
  document.addEventListener("visibilitychange", soundAgain);
  document.addEventListener("pointerdown", soundAgain); // Some phones give it back only to a touch.

  // The line can be gone after a while in the background, and still look open.
  let checking = 0;
  const lineThere = () => {
    window.clearTimeout(checking);
    if (over || !ready || document.hidden) return;
    unanswered = 1;
    send({ type: "ping" });
    checking = window.setTimeout(() => unanswered && finish("line"), BACK_MS);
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
    window.clearTimeout(heldBack);
    void awake?.release().catch(() => undefined);
    sound.removeEventListener("statechange", soundAgain);
    window.clearTimeout(giveUp);
    window.clearInterval(pings);
    cancelAnimationFrame(frame);
    stopMic();
    voice.flush();
    void sound.close().catch(() => undefined);
    if (socket && (socket.readyState === WebSocket.OPEN || socket.readyState === WebSocket.CONNECTING)) socket.close();
    void opened?.then((stream) => stream?.getTracks().forEach((track) => track.stop()));
    events.voiceLevel(0);
    events.ended(why);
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
          stopMic();
          events.mic("off");
        }
        break;
      case "no_voice":
        events.noVoice(String(said.back ?? ""));
        break;
      case "mic":
        stopMic();
        events.mic("off");
        events.closed(asClosed(said.closed) || "off", String(said.opens ?? ""));
        break;
      case "you":
        events.you(text);
        break;
      case "lost":
        events.lost(said.noisy === true);
        break;
      case "agent":
        if (!deaf) voice.then(() => events.agent(text));
        break;
      case "voice":
        if (!deaf && text) voice.line(text);
        break;
      case "flush":
        letGo();
        if (keptYes) events.kept(false);
        keptYes = "";
        voice.flush();
        awaitingPlayed = false;
        deaf = false;
        break;
      case "carry_on":
        if (said.nobody) echo.wrong();
        if (held && said.yes) keptYes = String(said.yes); // Said over his last words, so it's passed on once he has finished.
        carryOn();
        break;
      case "turn":
        if (deaf) break;
        awaitingPlayed = true;
        ear?.load(); // His greeting is here and still to be heard, so the line is free for a while.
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
        if (greeted && STATES.includes(String(said.state))) events.state(said.state as CallState);
        speaking = said.state === "speaking";
        if (said.state !== "listening") break;
        if (sound.state !== "running") {
          // The phone stopped the sound, and the server stopped waiting for it. What's left of it isn't an answer now.
          letGo();
          voice.flush();
          awaitingPlayed = false;
          if (keptYes) events.kept(false);
          keptYes = "";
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
    const protocol = window.location.protocol === "https:" ? "wss" : "ws";
    socket = new WebSocket(`${protocol}://${window.location.host}/ws/call`);
    socket.binaryType = "arraybuffer";
    socket.onopen = () => send({ type: "start" });
    socket.onmessage = (event) => {
      if (over) return;
      unanswered = 0;
      if (event.data instanceof ArrayBuffer) {
        if (!deaf) voice.pcm(new Uint8Array(event.data));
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
    socket.onclose = () => finish(hungUp ? "over" : ready ? "line" : "start");
  }

  function askForMic(): Promise<MediaStream> {
    soundFor("play-and-record");
    return navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
    });
  }

  async function micThenDial() {
    events.mic("asking");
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
    let stream: MediaStream | null = null;
    try {
      const first = opened;
      stream = first ? await first : await askForMic();
      opened = null; // Asked for once. "Turn it on again" asks afresh.
      if (!stream) throw new Error("refused");
      if (micWanted && !over) await sound.audioWorklet.addModule("/live-mic.js");
      if (!micWanted || over) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      closeMic = listen(stream);
      events.mic("on");
    } catch {
      stream?.getTracks().forEach((track) => track.stop());
      soundFor("playback");
      if (!over && micWanted) events.mic("refused");
    }
  }

  function listen(stream: MediaStream): () => void {
    const mic = new AudioWorkletNode(sound, "live-mic");
    const input = sound.createMediaStreamSource(stream);
    const mute = sound.createGain();
    mute.gain.value = 0;
    input.connect(mic);
    mic.connect(mute);
    mute.connect(sound.destination);

    let loudFrames = 0;
    let silentFrames = 0;
    let sentFrames = 0;
    let before: { pcm: ArrayBuffer; loud: boolean; his: boolean }[] = [];
    let hisToo = false; // The end of his own line can be in what is sent.
    const near = nearVoice();
    let wasHim = false;
    let words = false; // Something was still to be heard once his own voice was gone.

    const endOfSpeech = () => {
      const noisy = near.noisy() ? { noisy: true } : {};
      if (held) send({ type: "speech_end", left: awaitingPlayed ? voice.left() : MORE_TO_COME, ...noisy });
      else send(hisToo ? { type: "speech_end", left: 0, ...noisy } : { type: "speech_end", ...noisy });
      if (held) {
        window.clearTimeout(holding);
        holding = window.setTimeout(carryOn, HOLD_MS);
      }
      talking = false;
      loudFrames = 0;
    };

    const heard = (ear = ears(({ pcm, level, his }, sure) => {
      const hisTurn = speaking || voice.busy(); // Between two sentences there's nothing to play, but it's still his turn.
      const somebodyElse = echo.frame(near.voice(level, sure), his, talking);
      const loud = near.frame({ level, sure, talking, his: somebodyElse, lingers: echo.lingers() });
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
        before.push({ pcm, loud, his: !loud && echo.lingers() });
        if (before.length > BEFORE_FRAMES) before.shift();
        const lately = before.slice(-OVER_HIM_WITHIN);
        const overHim = echo.lingers() && !held;
        if (overHim ? !loud || lately.filter((frame) => frame.loud).length < OVER_HIM_FRAMES : loudFrames < START_FRAMES) return;
        if (hisTurn) hold();
        window.clearTimeout(holding); // They go on before it's known what they said first.
        talking = true;
        words = false;
        silentFrames = 0;
        const began = before.length - (overHim ? lately.length - lately.findIndex((frame) => frame.loud) : loudFrames);
        const lastHis = before.slice(0, Math.max(0, began)).findLastIndex((frame) => frame.his);
        const first = before.slice(Math.max(0, lastHis + 1 - (overHim ? BEFORE_OVER_HIM : 0)));
        hisToo = overHim;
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
      const enough = held && !words ? NOTHING_FRAMES : SILENCE_FRAMES;
      if (silentFrames >= enough || sentFrames >= LONGEST_FRAMES) endOfSpeech();
    }));
    if (greeted) ear.load(); // Turned on again in the middle of a call.
    mic.port.onmessage = (event: MessageEvent<{ pcm: ArrayBuffer; level: number }>) => heard.hear({ ...event.data, his: voice.level() });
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
        keptYes = text;
        events.kept(true);
        return;
      }
      cutHimOff();
      send({ type: "text", text });
    },
    end: () => {
      hungUp = true;
      send({ type: "hangup" });
      finish("over");
    },
  };
}
