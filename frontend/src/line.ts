import { squeeze, unfold } from "./small-sound.ts";

/** The call's line. To live.ts it is a WebSocket. Behind it the connection may break, on the way from Wi-Fi to 4G or in a lift, and the
 *  page comes back to the same call on a new one, with a key that only the two of them know. Both ends count the messages they take, and
 *  each sends again what the other hasn't had: everything arrives once and in its order. backend/app/transport/browser.py is the other
 *  end, and says how they speak. */

/** away: he can't be reached just now. back: he can. */
export type LineState = "away" | "back";

type Message = Record<string, unknown>;
type Item = { text: string } | { pcm: Int16Array } | { sound: ArrayBuffer; at: number };

const [CONNECTING, OPEN, CLOSING, CLOSED] = [0, 1, 2, 3];
const TICK_MS = 500;
const PING_MS = 2_000;
const PATIENCE_MS = 2_500; // For a sign of life after a ping. Where the way is long, four times there and back.
const SLEPT_MS = 3_000; // The page's clock stood still for so long. The phone was asleep, and the connection may not have lived through it.
const TELL_MS = 1_000; // A shorter break isn't worth a word.
const TRY_MS = 3_000; // For a new connection. One lost packet can hold it up for longer than the next one takes. That has half as long again.
const GIVE_UP_MS = 75_000; // He waits 45 seconds. For a while after that the page still learns how the call ended.

const FAR_MS = 200; // There and back. From here on the sound is made small.
const TOGETHER = 12; // Pieces from the microphone in one message, when several have waited.
const HIS_RATE = 24; // Samples a millisecond.
const DRY_WITHIN_MS = 30_000;
const DRY_MS = 4_000; // Within that time his voice was waited for so long, and nobody can follow it any more.
const GAP_COUNTS_MS = 2_000; // For this much of it, when the connection was gone. Two gaps are still all right.
const LATE_MS = 600; // Over what an answer takes at best. Quicker than that, and it isn't the line that keeps him.
const STUCK_MS = 7_000; // So long after they were sent, the caller's words haven't arrived.
const ROOM = 45; // Kilobytes a second. Where the page or his hello came that fast, a quarter of a megabyte beside the call did no harm. At 42 it did.
const TELLS = 20_000; // Bytes of a line of his. Fewer say nothing about how fast they come.

const SMALL = '{"type":"small"}';
const NO_SOUND = '{"type":"no_sound"}';
const CAUGHT_UP = '{"type":"caught_up"}';
/** Between the two ends of the line, and not counted. */
const OURS = new Set(["line", "gone", "pong"]);

const address = () => `${window.location.protocol === "https:" ? "wss" : "ws"}://${window.location.host}/ws/call`;

let warmed: WebSocket | null = null;

/** For the next call: a connection that was begun in the tap, before this code was here. */
export function bringLine(socket: WebSocket) {
  warmed = socket;
}

/** Connects while the browser still asks about the microphone. On a weak line that takes a second. */
export function warmLine() {
  if (warmed && warmed.readyState < CLOSING) return;
  try {
    warmed = new WebSocket(address());
  } catch {
    // The call itself finds out why.
  }
}

let before = ""; // The key of this page's last call. He may not have heard that it's over, and what was sent on it is gone from the balance.

export class Line {
  readyState = CONNECTING;
  onopen: (() => void) | null = null;
  onmessage: ((event: { data: string | ArrayBuffer }) => void) | null = null;
  onclose: (() => void) | null = null;

  private tell: (state: LineState) => void;
  private trip: number;
  private weak: boolean; // The page found it so, or it has shown itself so since.
  private key = Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) => byte.toString(16).padStart(2, "0")).join("");
  private after = before;
  private socket: WebSocket | null = null;
  private trying: WebSocket | null = null; // A connection that isn't open yet. Never two, since browsers let the second wait for the first.
  private triedAt = 0;
  private failed = 0;
  private nextTry = 0;
  private begun = false; // "start" was said, and may have been heard.
  private known = false; // The other end has answered.
  private settled = false; // And knows where we were.
  private openedAt = 0;

  private waiting: Item[] = []; // Not sent yet.
  private unsure: Item[] = []; // Sent, and not confirmed.
  private sent = 0; // Together with those that are confirmed.
  private got = 0;

  private heardAt = performance.now();
  private awakeAt = performance.now(); // Since when it can be said that nothing was heard.
  private pingedAt = 0; // A ping without its pong.
  private lastPing = 0;
  private took = 0; // The last answer.
  private atBest = Infinity;
  private doubted = false; // Nothing has come for too long.
  private awaySince = 0;
  private told = false;
  private tickedAt = Date.now(); // By the phone's clock: in Safari the other one stands still too while the phone sleeps.
  private timer: number;

  private asked = false; // For small sound, both ways.
  private smallOut = false;
  private smallIn = false;
  private step = 0;
  private silent = false; // No sound any more on this call.

  private turn: unknown; // The number of his last turn, so that he knows which one was played to its end.
  private saying = ""; // What he is saying just now, or said last.
  private toRead = ""; // Of that, what was put up to be read when the sound was given up.
  private unread = ""; // A sentence of his that hasn't come with sound yet, nor to be read.
  private talking = false; // There is more of it to come.
  private until = 0; // By then, all of his voice that is here has been played. 0: nothing of this line is here yet.
  private cushion: ArrayBuffer[] = [];
  private cushionTimer = 0;
  private dry: { at: number; ms: number }[] = [];
  private line = { from: 0, size: 0 }; // Of what he is saying: when its first piece came, and how many bytes since.
  private fastest: number; // What this connection has brought so far, at its best.

  /** `trip`: how long there and back takes on this connection, as far as the page knows. `weak`: the sound is made small from the start.
   *  `fastest`: how many kilobytes a second the page came at, or 0. */
  constructor(tell: (state: LineState) => void, trip = 0, weak = false, fastest = 0) {
    this.tell = tell;
    this.fastest = fastest;
    this.trip = trip;
    this.atBest = trip || Infinity;
    this.weak = weak;
    this.timer = window.setInterval(() => this.tick(), TICK_MS);
    window.addEventListener("online", this.changed);
    window.addEventListener("pageshow", this.look);
    window.addEventListener("pagehide", this.leave);
    document.addEventListener("visibilitychange", this.look);
    const ready = warmed && warmed.readyState < CLOSING ? warmed : undefined;
    warmed = null;
    this.dial(ready);
  }

  send(data: string | ArrayBuffer) {
    if (this.readyState !== OPEN) return;
    if (typeof data !== "string") {
      if (!this.silent) this.waiting.push({ pcm: new Int16Array(data) });
    } else {
      const { type } = JSON.parse(data) as Message;
      if (type === "start") return this.start();
      if (type === "ping") return this.onmessage?.({ data: '{"type":"pong"}' }); // This line has pings of its own, and says itself when it's lost.
      this.waiting.push({ text: type === "played" ? JSON.stringify({ type, n: this.turn }) : data });
    }
    this.flush();
  }

  close() {
    if (this.readyState !== CLOSED) this.end();
  }

  /** Whether something else can come beside his voice. On a weak line it can where something came much faster than he speaks. */
  hasRoom() {
    return !this.silent && (!this.weak || this.fastest >= ROOM);
  }

  // ---- The connection ----

  private dial(ready?: WebSocket) {
    let socket: WebSocket;
    try {
      socket = ready ?? new WebSocket(address());
    } catch {
      return this.tryLater();
    }
    socket.binaryType = "arraybuffer";
    this.trying = socket;
    this.triedAt = performance.now();
    socket.onopen = () => this.opened(socket);
    socket.onclose = () => {
      if (socket === this.trying) this.tryLater();
      else if (socket === this.socket) this.broke();
    };
    if (socket.readyState === OPEN) queueMicrotask(() => this.opened(socket));
  }

  private tryLater() {
    this.trying = null;
    this.failed += 1;
    this.nextTry = performance.now() + Math.min(3_000, 250 * 2 ** this.failed);
  }

  private opened(socket: WebSocket) {
    if (socket !== this.trying) return;
    this.trying = null;
    if (this.socket) shut(this.socket);
    this.socket = socket;
    this.settled = this.doubted = false;
    this.failed = this.pingedAt = 0;
    this.openedAt = performance.now();
    socket.onmessage = (event) => this.hear(event.data);
    if (this.readyState === CONNECTING) {
      this.readyState = OPEN;
      this.onopen?.(); // live.ts says "start".
    } else if (this.begun) socket.send(JSON.stringify({ type: "again", line: this.key, got: this.got, more: true }));
    else this.start();
  }

  private start() {
    this.socket?.send(JSON.stringify({ type: "start", line: this.key, after: this.after || undefined }));
    before = this.key;
    this.begun = this.settled = true;
    if (this.weak || this.trip > FAR_MS) this.askSmall();
    this.flush();
  }

  private broke() {
    this.socket = null;
    this.settled = false;
    this.away();
    this.nextTry = 0;
    this.tick();
  }

  private tick(): void {
    if (this.readyState === CLOSED) return;
    this.look();
    const now = performance.now();
    if (this.known && now - Math.max(this.heardAt, this.awakeAt) > GIVE_UP_MS) return this.lost();

    const patience = Math.max(PATIENCE_MS, 4 * this.trip);
    if (this.socket && this.settled) {
      const quiet = this.talking && this.until > 0 && now > this.until; // In the middle of a line.
      if (!this.pingedAt && now - this.lastPing >= (quiet ? TICK_MS : PING_MS)) this.ping(); // It also says what we have had, so he goes on sending.
      else if (this.pingedAt && now - Math.max(this.pingedAt, this.heardAt) > patience) this.doubt(); // Not a word, and an answer is due.
    } else if (this.socket && now - this.openedAt > patience) this.doubt(); // No answer to "again".
    if (this.awaySince && now - this.awaySince > TELL_MS) this.say("away");

    if (this.trying && now - this.triedAt > Math.max(TRY_MS, 6 * this.trip) * 1.5 ** Math.min(this.failed, 4)) {
      this.dropTry();
      this.letGo(); // Some iPhones give a page no other connection while the one before is open.
      this.failed += 1;
      this.nextTry = 0;
    }
    if ((!this.socket || this.doubted) && !this.trying && now >= this.nextTry) this.dial();

    const oldest = this.unsure.find((item) => "sound" in item) as { at: number } | undefined;
    if (oldest && now - oldest.at > STUCK_MS && !this.awaySince) this.goSilent();
  }

  private ping() {
    this.pingedAt = this.lastPing = performance.now();
    this.socket?.send(JSON.stringify({ type: "ping", got: this.got }));
  }

  private doubt() {
    if (this.doubted) return;
    this.doubted = true;
    this.away();
    this.say("away"); // It has been quiet for long enough.
  }

  private away() {
    if (this.known) this.awaySince ||= performance.now();
  }

  private isBack() {
    this.doubted = false;
    this.dropTry();
    if (!this.awaySince) return;
    this.awaySince = 0;
    const silence = performance.now() - this.until;
    if (this.talking && this.until && silence > 0) this.ranDry(Math.min(silence, GAP_COUNTS_MS)); // One gap isn't a slow line. Several are.
    this.until = 0;
    this.say("back");
  }

  private say(state: LineState) {
    if (this.told === (state === "away") || !this.known) return;
    this.told = state === "away";
    this.tell(state);
  }

  /** Whether the phone was asleep. The connection may be gone then and still look open, and it takes seconds to be sure of that. So a new
   *  one is begun at once, and the call goes on with whichever answers first. */
  private look = () => {
    const slept = Date.now() - this.tickedAt > SLEPT_MS;
    this.tickedAt = Date.now();
    if (slept) this.changed();
  };

  /** The phone was asleep, or it is on another network. */
  private changed = () => {
    if (this.readyState !== OPEN || !this.known) return;
    this.awakeAt = performance.now();
    this.dropTry();
    this.failed = this.nextTry = 0;
    this.away();
    this.doubted = !!this.socket;
    if (this.settled) this.ping();
    this.tick();
  };

  /** The page is closed or loaded again, and the call with it. */
  private leave = () => {
    if (this.socket?.readyState === OPEN && this.settled) this.socket.send('{"type":"hangup"}');
    this.lost();
  };

  private lost() {
    this.end();
    this.onclose?.();
  }

  private end() {
    this.readyState = CLOSED;
    window.clearInterval(this.timer);
    window.clearTimeout(this.cushionTimer);
    window.removeEventListener("online", this.changed);
    window.removeEventListener("pageshow", this.look);
    window.removeEventListener("pagehide", this.leave);
    document.removeEventListener("visibilitychange", this.look);
    this.dropTry();
    if (this.socket) shut(this.socket, 1000);
    this.socket = null;
  }

  /** Of a connection that hasn't answered for a while. What was on its way comes again on the next one. */
  private letGo() {
    if (this.socket) shut(this.socket);
    this.socket = null;
    this.settled = false;
  }

  private dropTry() {
    if (this.trying) shut(this.trying);
    this.trying = null;
  }

  // ---- What we say ----

  private flush() {
    let words = false;
    while (this.socket?.readyState === OPEN && this.settled && this.waiting.length) {
      let item = this.waiting.shift()!;
      if ("pcm" in item) item = this.soundOf(item.pcm);
      if ("sound" in item) item.at = performance.now();
      if ("text" in item && item.text === SMALL) this.smallOut = true;
      words ||= "text" in item;
      this.sent += 1;
      this.unsure.push(item);
      this.socket.send("text" in item ? item.text : (item as { sound: ArrayBuffer }).sound);
    }
    if (words && !this.pingedAt) this.ping(); // Somebody waits for an answer now, so a dead connection has to show soon.
  }

  private soundOf(pcm: Int16Array): Item {
    const together = [pcm];
    for (let next = this.waiting[0]; next && "pcm" in next && together.length < TOGETHER; next = this.waiting[0]) {
      together.push(next.pcm);
      this.waiting.shift();
    }
    const all = together.length > 1 ? Int16Array.from(together.flatMap((part) => Array.from(part))) : pcm;
    if (!this.smallOut) return { sound: all.buffer as ArrayBuffer, at: 0 };
    const { small, at } = squeeze(all, this.step);
    this.step = at;
    return { sound: small, at: 0 };
  }

  /** `got`: so many of our messages the other end has had. */
  private confirm(got: unknown) {
    if (typeof got === "number") this.unsure.splice(0, Math.max(0, got - (this.sent - this.unsure.length)));
  }

  /** Whatever it brought before doesn't count any more. */
  private isWeak() {
    this.weak = true;
    this.fastest = 0;
    this.askSmall();
  }

  private askSmall() {
    if (this.asked || this.silent) return;
    this.asked = true;
    this.waiting.unshift({ text: SMALL });
  }

  // ---- What we hear ----

  private hear(data: string | ArrayBuffer) {
    this.heardAt = performance.now();
    const said = typeof data === "string" ? (JSON.parse(data) as Message) : null;
    if (said && OURS.has(String(said.type))) return this.settle(said);
    this.known = true;
    this.got += 1;
    this.isBack();
    if (!said) {
      if (this.line.from) this.line.size += (data as ArrayBuffer).byteLength;
      else this.line = { from: this.heardAt, size: 0 };
      return this.hisVoice(data as ArrayBuffer);
    }
    switch (said.type) {
      case "small":
        this.smallIn = true;
        return;
      case "agent":
        this.putUp();
        this.saying = this.unread = String(said.text ?? "");
        this.toRead = "";
        if (this.heardAt > this.until) this.until = 0;
        break;
      case "state":
        this.talking = said.state === "speaking";
        break;
      case "turn":
        this.putUp();
        if (this.line.size > TELLS) this.fastest = Math.max(this.fastest, this.line.size / (this.heardAt - this.line.from || 1));
        this.line = { from: 0, size: 0 };
        this.talking = false;
        this.turn = said.n;
        this.toRead = "";
        break;
      case "voice":
        this.unread = "";
        if (said.text === this.toRead) return; // It's being read already.
        break;
      case "flush":
        this.line = { from: 0, size: 0 };
        this.talking = false;
        this.until = this.cushion.length = 0;
        this.toRead = this.unread = "";
        break;
    }
    this.play();
    this.onmessage?.({ data: data as string });
  }

  private settle(said: Message) {
    if (said.type === "gone") {
      if (this.known) return this.lost();
      this.begun = false; // He never heard our first words either, so the next connection says them again.
      this.sent -= this.unsure.length;
      this.waiting.unshift(...this.unsure.splice(0));
      return;
    }
    this.known = true;
    this.confirm(said.got);
    if (said.type === "pong" && this.pingedAt) {
      const took = (this.took = this.heardAt - this.pingedAt);
      this.atBest = Math.min(this.atBest, took);
      this.trip = this.trip ? 0.7 * this.trip + 0.3 * took : took;
      this.pingedAt = 0;
      if (this.trip > FAR_MS) this.askSmall();
    }
    if (said.type === "line") {
      this.isWeak(); // A connection that has broken once isn't a good one.
      this.sent -= this.unsure.length;
      this.waiting.unshift(...this.unsure.splice(0)); // Before anything new, and in the form it had.
      this.waiting = this.waiting.filter((item) => !("text" in item && item.text === CAUGHT_UP)); // Of a gap before this one.
      this.waiting.push({ text: CAUGHT_UP }); // Until then he takes no yes from the gap. There may be a "no" behind it.
      this.settled = true;
    }
    this.isBack();
    this.flush();
  }

  /** Where the way is long, the beginning of a line waits for a little more of it, so that a lost packet isn't heard. After a silence it
   *  waits for more: a few longer pieces of him are easier to follow than many short ones. */
  private hisVoice(data: ArrayBuffer) {
    if (this.silent) return;
    this.unread = "";
    const pcm = this.smallIn ? unfold(data).buffer : data;
    if (!this.cushion.length && this.heardAt < this.until) return this.hand(pcm);
    this.cushion.push(pcm);
    const enough = (this.trip > FAR_MS / 2 ? Math.min(900, 1.2 * this.trip) : 0) + this.silence();
    if (this.cushion.reduce((sum, part) => sum + lasts(part), 0) >= enough) this.play();
    else this.cushionTimer ||= window.setTimeout(() => this.play(), enough);
  }

  private play() {
    window.clearTimeout(this.cushionTimer);
    this.cushionTimer = 0;
    if (this.cushion.length && this.talking && this.until && this.isLate()) this.ranDry(performance.now() - this.until);
    this.cushion.splice(0).forEach((part) => this.hand(part));
  }

  private hand(pcm: ArrayBuffer) {
    this.until = Math.max(performance.now(), this.until) + lasts(pcm);
    this.onmessage?.({ data: pcm });
  }

  /** Whether the line keeps his voice, or it isn't made yet: then a ping is answered as quickly as ever. */
  private isLate() {
    const now = performance.now();
    return Math.max(this.took, this.pingedAt ? now - this.pingedAt : 0) > this.atBest + LATE_MS;
  }

  /** In the middle of a line he was silent for so long. */
  private ranDry(ms: number) {
    if (this.smallIn) this.dry.push({ at: performance.now(), ms });
    if (this.silence() > DRY_MS) this.goSilent();
    this.isWeak();
    this.flush();
  }

  private silence() {
    this.dry = this.dry.filter((one) => performance.now() - one.at < DRY_WITHIN_MS);
    return this.dry.reduce((sum, one) => sum + one.ms, 0);
  }

  /** The line is too weak even for small sound, so the call goes on in writing. What he was saying stays up for as long as it takes to
   *  read: a read-back that couldn't be heard to its end has to be there to its end. */
  private goSilent() {
    if (this.silent) return;
    this.silent = true;
    const texts = this.waiting.filter((item) => "text" in item);
    // First, or half of what the caller was saying would be taken for all of it.
    this.waiting = [{ text: texts.length < this.waiting.length ? '{"type":"no_sound","lost":true}' : NO_SOUND }, ...texts];
    this.cushion.length = 0;
    if (this.talking) {
      this.unread = this.toRead = this.saying;
      this.putUp();
    }
    this.flush();
  }

  /** Without sound, each sentence is there for as long as it takes to read. The server sees to that, but for those it had made with sound. */
  private putUp() {
    if (this.silent && this.unread) this.onmessage?.({ data: JSON.stringify({ type: "voice", text: this.unread }) });
    this.unread = "";
  }
}

/** Milliseconds of his voice. */
const lasts = (pcm: ArrayBuffer) => pcm.byteLength / 2 / HIS_RATE;

/** 4000: he isn't hung up on, this connection only isn't needed any more. */
function shut(socket: WebSocket, code = 4000) {
  socket.onopen = socket.onmessage = socket.onclose = null;
  socket.close(code);
}
