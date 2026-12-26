/** The page's end of the line, with connections and a clock that the test moves. The other end is in backend/tests/test_line.py. */
import assert from "node:assert/strict";
import { afterEach, beforeEach, mock, test } from "node:test";

type Said = Record<string, unknown>;

/** A connection as the browser gives it. It opens, breaks and answers only when a test says so. */
class Socket extends EventTarget {
  static all: Socket[] = [];
  readyState = 0;
  binaryType = "";
  sent: (string | ArrayBuffer)[] = [];
  answered = 0; // Of its pings.
  code = 0;
  onopen: (() => void) | null = null;
  onmessage: ((event: { data: string | ArrayBuffer }) => void) | null = null;
  onclose: (() => void) | null = null;
  constructor(_address: string) {
    super();
    Socket.all.push(this);
  }
  send(data: string | ArrayBuffer) {
    this.sent.push(data);
  }
  close(code = 1005) {
    this.readyState = 3;
    this.code = code;
  }

  opens() {
    this.readyState = 1;
    this.onopen?.();
    return this;
  }
  breaks() {
    this.readyState = 3;
    this.onclose?.();
  }
  hears(...messages: (Said | ArrayBuffer)[]) {
    for (const one of messages) this.onmessage?.({ data: one instanceof ArrayBuffer ? one : JSON.stringify(one) });
  }
  /** What the page has said on it, without its pings. */
  get said() {
    return this.sent.map((one) => (typeof one === "string" ? (JSON.parse(one) as Said) : one)).filter((one) => one instanceof ArrayBuffer || one.type !== "ping");
  }
  get pings() {
    return this.sent.filter((one) => typeof one === "string" && one.includes('"ping"')).length;
  }
}

const page = Object.assign(new EventTarget(), { location: { protocol: "https:", host: "desk" }, setInterval, clearInterval, setTimeout, clearTimeout });
const paper = Object.assign(new EventTarget(), { hidden: false });
Object.assign(globalThis, { window: page, document: paper, WebSocket: Socket });
const { Line } = await import("../src/line.ts");

const lines: { close(): void }[] = [];

/** A page on a call. `heard` is all that live.ts was given, `states` what the visitor is told of the line. */
function call({ trip = 0, weak = false, fastest = 0 } = {}) {
  const states: string[] = [], heard: (Said | ArrayBuffer)[] = [];
  let closed = 0;
  const line = new Line((state) => states.push(state), trip, weak, fastest);
  lines.push(line);
  line.onopen = () => line.send('{"type":"start"}');
  line.onmessage = ({ data }) => heard.push(typeof data === "string" ? (JSON.parse(data) as Said) : data);
  line.onclose = () => (closed += 1);
  return {
    line, states, heard,
    says: (...lines: string[]) => lines.forEach((text) => line.send(JSON.stringify({ type: "text", text }))),
    texts: () => heard.map((one) => (one instanceof ArrayBuffer ? "sound" : (one.text ?? one.type))),
    closed: () => closed,
  };
}

/** The newest connection. */
const last = () => Socket.all.at(-1)!;
const kinds = (socket: Socket) => socket.said.map((one) => (one instanceof ArrayBuffer ? "sound" : (one.text ?? one.type)));

/** Lets the time go by, and the page's timers with it. An `alive` connection answers its pings. */
function pass(ms: number, alive?: Socket) {
  for (let gone = 0; gone < ms; gone += 50) {
    clock += 50;
    mock.timers.tick(50);
    if (!alive || alive.pings === alive.answered) continue;
    alive.answered = alive.pings;
    alive.hears({ type: "pong" });
  }
}

let clock = 0;
let asleep = 0; // No timer runs then, and in Safari the page's own clock stands still too.

beforeEach(() => {
  clock = 1_000;
  asleep = 0;
  mock.timers.enable({ apis: ["setTimeout", "setInterval"] });
  mock.method(performance, "now", () => clock);
  mock.method(Date, "now", () => 1_800_000_000_000 + clock + asleep);
  for (const name of ["setInterval", "clearInterval", "setTimeout", "clearTimeout"] as const) Object.assign(page, { [name]: globalThis[name] });
  Socket.all = [];
});
afterEach(() => {
  lines.splice(0).forEach((line) => line.close());
  mock.timers.reset();
  mock.restoreAll();
});

const voice = (ms: number) => new Int16Array(24 * ms).fill(1000).buffer as ArrayBuffer;
const small = (ms: number) => new ArrayBuffer(4 + 12 * ms);

test("after a break the page comes back with its key, and each sends what the other hasn't had", () => {
  const { says, texts, states } = call();
  const first = last().opens();
  const [start] = first.said as Said[];
  assert.match(String(start.line), /^[0-9a-f]{32}$/);
  first.hears({ type: "ready" }, { type: "agent", text: "Payments desk." });
  says("one", "two");
  first.hears({ type: "pong", got: 1 });
  first.breaks();
  says("three");
  const second = last().opens();
  assert.notEqual(second, first);
  assert.deepEqual(second.said, [{ type: "again", line: start.line, got: 2, more: true }], "nothing else before he has answered");
  second.hears({ type: "line", got: 1 });
  assert.deepEqual(kinds(second), ["again", "two", "small", "three", "caught_up"], "and until the last of it he takes no yes: a \"no\" can be behind it");
  second.hears({ type: "you", text: "two" });
  assert.deepEqual(texts(), ["ready", "Payments desk.", "two"]);
  assert.deepEqual(states, [], "a break this short isn't worth a word");
});

test("what he has confirmed is never sent again", () => {
  const { says } = call({ weak: true });
  let socket = last().opens();
  socket.hears({ type: "ready" });
  for (let i = 0; i < 5; i++) {
    says(`line ${i}`);
    const got = 2 * i + 2; // With the request for small sound, and the end of each gap.
    socket.hears({ type: "pong", got });
    socket.breaks();
    socket = last().opens();
    socket.hears({ type: "line", got });
    assert.deepEqual(kinds(socket), ["again", "caught_up"]);
  }
});

test("he is told once that the gap is over, behind the last of what waited, also when it breaks again at once", () => {
  const { says } = call({ weak: true });
  last().opens().hears({ type: "small" }, { type: "ready" }, { type: "line", got: 1 });
  last().breaks();
  says("Yes, send it.");
  last().opens().hears({ type: "line", got: 1 });
  assert.deepEqual(kinds(last()), ["again", "Yes, send it.", "caught_up"]);
  last().breaks();
  says("No, wait.");
  last().opens().hears({ type: "line", got: 1 });
  assert.deepEqual(kinds(last()), ["again", "Yes, send it.", "No, wait.", "caught_up"]);
});

test("a dead connection that still looks open is noticed and told, and another one is begun", () => {
  const { line, states, says } = call();
  const dead = last().opens();
  dead.hears({ type: "ready" });
  pass(10_000, dead);
  assert.deepEqual(states, []);
  says("Yes, send it.");
  pass(3_050);
  assert.deepEqual(states, ["away"], "three seconds after saying something");
  const next = last();
  assert.notEqual(next, dead);
  next.opens().hears({ type: "line", got: 0 });
  assert.deepEqual(states, ["away", "back"]);
  assert.equal(kinds(next).filter((one) => one === "Yes, send it.").length, 1);
  assert.equal(dead.code, 4000, "it is let go, and that isn't a goodbye");
});

test("it's noticed too when the connection dies right after he was heard", () => {
  const { line, states } = call();
  const dead = last().opens();
  dead.hears({ type: "ready" });
  pass(2_050); // The page has asked, and before the answer came his voice did.
  assert.equal(dead.pings, 1);
  dead.hears({ type: "state", state: "speaking" }, voice(200));
  pass(3_000);
  assert.deepEqual(states, ["away"]);
});

test("on a far line it isn't given up too soon", () => {
  const { line, states } = call({ trip: 900 });
  const slow = last().opens();
  slow.hears({ type: "ready" });
  for (let answered = 0; answered < 6; answered++) {
    for (let i = 0; slow.pings === answered && i < 100; i++) pass(50);
    pass(3_000);
    slow.hears({ type: "pong" });
  }
  assert.deepEqual(states, []);
  assert.equal(Socket.all.length, 1);
});

test("a phone that was asleep begins a new connection at once, and goes on with whichever answers first", () => {
  for (const lives of [true, false]) {
    Socket.all = [];
    const { line, states } = call();
    const old = last().opens();
    old.hears({ type: "ready" });
    pass(4_000, old);
    asleep += 20_000;
    paper.dispatchEvent(new Event("visibilitychange"));
    assert.equal(Socket.all.length, 2, "without waiting for a timer");
    if (lives) {
      old.hears({ type: "pong" });
      assert.equal(last().code, 4000, "the new one isn't needed");
    } else last().opens().hears({ type: "line", got: 0 });
    pass(5_000, lives ? old : last());
    assert.deepEqual(states, [], "back before it's worth a word");
    assert.equal(Socket.all.length, 2);
    line.close();
  }
});

test("a phone that comes back to the network doesn't wait for its next try", () => {
  const { line } = call();
  const first = last().opens();
  first.hears({ type: "ready" });
  first.breaks();
  for (let i = 0; i < 5; i++) {
    last().breaks();
    pass(3_000);
  }
  last().breaks();
  const before = Socket.all.length;
  page.dispatchEvent(new Event("online"));
  assert.equal(Socket.all.length, before + 1);
});

test("a try that hangs makes way for another, each with more patience, and never two at once", () => {
  call();
  const dead = last().opens();
  dead.hears({ type: "ready" });
  dead.breaks();
  const began: number[] = [];
  for (let known = 1; clock < 42_000; pass(50)) {
    if (Socket.all.length > known) began.push(clock), (known = Socket.all.length);
    assert.ok(Socket.all.filter((one) => one.readyState === 0).length <= 1);
  }
  const waits = began.slice(1).map((at, i) => (at - began[i]) / 1000);
  assert.ok(waits.length === 4 && waits[0] <= 3.5 && waits[3] <= 11 && waits.every((one, i) => one > (waits[i - 1] ?? 2.9)), `${waits}`);
  last().opens().hears({ type: "line", got: 0 });
  assert.equal(kinds(last())[0], "again");
});

test("a connection that looks open and is dead is closed before the second try", () => {
  call();
  const dead = last().opens();
  dead.hears({ type: "ready" });
  while (Socket.all.length < 2) pass(50);
  assert.equal(dead.code, 0, "it may still answer");
  while (Socket.all.length < 3) pass(50);
  assert.equal(dead.code, 4000, "some iPhones give a page no other connection while the one before is open");
});

test("when he has forgotten the call it's over, and one he never heard of is begun again", () => {
  const { line, closed } = call();
  last().opens().hears({ type: "ready" });
  last().breaks();
  last().opens().hears({ type: "gone" });
  assert.equal(closed(), 1);
  line.close();

  const another = call();
  last().opens().breaks(); // Before any answer: the start may never have arrived.
  last().opens().hears({ type: "gone" });
  last().breaks();
  const { type, line: key } = last().opens().said[0] as Said;
  assert.equal(type, "start");
  assert.equal(another.closed(), 0);
  another.line.close();

  call({ weak: true });
  last().opens().breaks();
  last().opens().hears({ type: "gone" });
  last().breaks();
  assert.deepEqual(kinds(last().opens()), ["start", "small"], "with all that went with it, or his voice comes in full size over a weak line");
  assert.equal((last().said[0] as Said).after, key, "and with the call before it, whose balance the next one goes on with");
});

test("the page tries for as long as he waits, and then says so", () => {
  const { line, closed, states } = call();
  last().opens().hears({ type: "ready" });
  last().breaks();
  pass(50_000);
  assert.equal(closed(), 0);
  assert.ok(Socket.all.length < 30, `${Socket.all.length} tries`);
  pass(26_000);
  assert.deepEqual([closed(), states], [1, ["away"]]);
  const before = Socket.all.length;
  pass(10_000);
  assert.equal(Socket.all.length, before, "and stops trying");
});

test("a closed page says goodbye, and one that hangs up too", () => {
  const { closed } = call();
  const socket = last().opens();
  socket.hears({ type: "ready" });
  page.dispatchEvent(new Event("pagehide"));
  assert.deepEqual([kinds(socket).at(-1), socket.code, closed()], ["hangup", 1000, 1]);
  const another = call();
  last().opens().hears({ type: "ready" });
  another.line.close();
  assert.equal(last().code, 1000);
});

test("the next call names the one before, which he may not know is over", () => {
  const one = call();
  const key = (last().opens().said[0] as Said).line;
  one.line.close();
  const two = call();
  const start = last().opens().said[0] as Said;
  assert.equal(start.after, key);
  assert.notEqual(start.line, key);
  two.line.close();
});

test("on a weak line the sound is small both ways", () => {
  const { line, heard } = call({ weak: true });
  const socket = last().opens();
  line.send(new Int16Array(640).buffer);
  assert.deepEqual(kinds(socket), ["start", "small", "sound"]);
  assert.equal((socket.said.at(-1) as ArrayBuffer).byteLength, 4 + 320);
  socket.hears({ type: "small" }, { type: "ready" }, small(200));
  assert.equal((heard.at(-1) as ArrayBuffer).byteLength, voice(200).byteLength, "live.ts hears what it always did");
});

test("a weak line that brought his voice fast enough has room for more", () => {
  const { line } = call({ weak: true });
  const socket = last().opens();
  /** So many pieces of a fifth of a second, one every so many milliseconds. */
  const says = (pieces: number, every: number) => {
    socket.hears({ type: "agent", text: "A line of his." }, { type: "state", state: "speaking" });
    for (let i = 0; i < pieces; i++) (clock += every), socket.hears(small(200));
    socket.hears({ type: "turn", n: 1 });
    return line.hasRoom();
  };
  socket.hears({ type: "ready" }, { type: "small" });
  assert.equal(line.hasRoom(), false, "nothing is known yet");
  assert.equal(says(30, 56), false, "as at 330 kbit/s, where more than the call got in its way");
  assert.equal(says(3, 5), false, "a word or two say nothing about the line");
  clock += 60_000; // The caller speaks.
  assert.equal(says(30, 48), true, "as at 500 kbit/s");
  assert.equal(says(30, 150), true, "he may be slow because his voice is still being made. The line hasn't changed");
  socket.breaks();
  last().opens().hears({ type: "line", got: 0 });
  assert.equal(line.hasRoom(), false, "nothing is known of the next connection");
});

test("it has room as well where the page came fast enough, since a far line brings a short hello slowly", () => {
  for (const [fastest, room] of [[60, true], [37, false]] as const) {
    const { line } = call({ trip: 300, weak: true, fastest });
    const socket = last().opens();
    assert.equal(line.hasRoom(), room);
    socket.hears({ type: "ready" });
    socket.breaks();
    last().opens().hears({ type: "line", got: 0 });
    assert.equal(line.hasRoom(), false, "the page didn't come on this connection");
  }
});

test("a good line has room for more, until it keeps his voice or breaks", () => {
  const speaks = [{ type: "ready" }, { type: "agent", text: "A line." }, { type: "state", state: "speaking" }, voice(200)];
  const kept = call({ trip: 60 }).line, broken = call({ trip: 60 }).line;
  const [first, second] = Socket.all.map((socket) => socket.opens());
  first.hears(...speaks);
  second.hears(...speaks);
  assert.deepEqual([kept.hasRoom(), broken.hasRoom()], [true, true]);
  second.breaks();
  pass(1_600); // The first one doesn't even answer its pings.
  first.hears(voice(200));
  last().opens().hears({ type: "line", got: 0 });
  assert.deepEqual([kept.hasRoom(), broken.hasRoom()], [false, false]);
});

test("a good line keeps the whole sound until it breaks or keeps his voice", () => {
  const { line } = call({ trip: 60 });
  const socket = last().opens();
  socket.hears({ type: "ready" }, { type: "agent", text: "A line." }, { type: "state", state: "speaking" }, voice(200));
  line.send(new Int16Array(640).buffer);
  assert.equal((socket.said.at(-1) as ArrayBuffer).byteLength, 1280);
  pass(1_600);
  socket.hears(voice(200));
  assert.equal(kinds(socket).at(-1), "small");
});

test("what he is told was played to the end has the number of his turn", () => {
  const { line } = call();
  const socket = last().opens();
  socket.hears({ type: "ready" }, { type: "agent", text: "One." }, { type: "turn", n: 1 });
  line.send('{"type":"played"}');
  assert.deepEqual(socket.said.at(-1), { type: "played", n: 1 });
  socket.breaks();
  line.send('{"type":"played"}'); // Played in the gap. By now he is at the next one.
  last().opens().hears({ type: "line", got: 1 }, { type: "agent", text: "Two." }, { type: "turn", n: 2 });
  assert.deepEqual(last().said.filter((one) => !(one instanceof ArrayBuffer) && one.type === "played"), [{ type: "played", n: 1 }]);
  line.send('{"type":"played"}');
  assert.deepEqual(last().said.at(-1), { type: "played", n: 2 });
});

test("what waited together leaves together, and in its order", () => {
  const { line, says } = call();
  last().opens().hears({ type: "ready" });
  last().breaks();
  for (let i = 0; i < 14; i++) line.send(new Int16Array(640).fill(i).buffer);
  says("after it");
  last().opens().hears({ type: "line", got: 0 });
  const said = last().said.slice(1).filter((one) => one instanceof ArrayBuffer || one.type === "text");
  assert.deepEqual(said.map((one) => (one instanceof ArrayBuffer ? "sound" : one.text)), ["sound", "sound", "after it"]);
});

test("on a far line he begins with a little in hand, and what follows him keeps its place", () => {
  const { line, texts } = call({ trip: 400 });
  const socket = last().opens();
  socket.hears({ type: "ready" }, { type: "agent", text: "A line." }, { type: "state", state: "speaking" }, voice(200));
  assert.equal(texts().at(-1), "state");
  socket.hears(voice(200), voice(200));
  assert.deepEqual(texts().slice(-3), ["sound", "sound", "sound"]);
  pass(100);
  socket.hears(voice(200));
  assert.equal(texts().at(-1), "sound", "and from then on at once");
  pass(2_000, socket);
  socket.hears({ type: "agent", text: "Short." }, { type: "state", state: "speaking" }, voice(200), { type: "turn" });
  assert.deepEqual(texts().slice(-4), ["Short.", "state", "sound", "turn"], "a short line isn't held back");
});

test("a line too weak for sound goes on in writing, and the sentence he was in stays to be read", () => {
  const { line, heard, says } = call({ trip: 700, weak: true });
  const socket = last().opens();
  socket.hears({ type: "small" }, { type: "ready" }, { type: "agent", text: "A long read-back." }, { type: "state", state: "speaking" });
  let seconds = 0;
  for (; !kinds(socket).includes("no_sound") && seconds < 30; seconds += 0.5) {
    pass(500);
    socket.hears(small(200));
    if (seconds % 3 === 2) socket.hears({ type: "pong" }); // The answers to its pings are as late as his voice.
  }
  assert.ok(seconds > 3 && seconds < 14, `after ${seconds} s`);
  assert.deepEqual(heard.at(-1), { type: "voice", text: "A long read-back." });
  const before = heard.length;
  socket.hears(small(200));
  line.send(new Int16Array(640).buffer);
  assert.equal(heard.length, before, "nothing more of his voice");
  says("Yes.");
  assert.equal(kinds(socket).at(-1), "Yes.", "nor of the microphone");
});

test("without sound each sentence of his is there to be read, and none of them twice", () => {
  for (const sentToo of [false, true]) {
    const { line, heard } = call({ weak: true });
    const toRead = () => heard.filter((one) => !(one instanceof ArrayBuffer) && one.type === "voice").map((one) => (one as Said).text);
    last().opens().hears({ type: "small" }, { type: "ready" }, { type: "agent", text: "One." }, { type: "state", state: "speaking" }, small(400));
    for (const got of [1, 2, 3]) {
      pass(8_000);
      last().opens().hears({ type: "line", got }, small(400));
    }
    assert.ok(kinds(last()).includes("no_sound"));
    if (sentToo) last().hears({ type: "voice", text: "One." });
    assert.deepEqual(toRead(), ["One."]);
    last().hears({ type: "flush" }, { type: "agent", text: "One." }, { type: "state", state: "speaking" }, { type: "voice", text: "One." }, { type: "turn", n: 1 });
    assert.deepEqual(toRead(), ["One.", "One."], "the caller asked for it again");
    last().hears({ type: "agent", text: "Two." }, small(400), { type: "agent", text: "Three." }, { type: "voice", text: "Three." }, { type: "turn", n: 2 });
    assert.deepEqual(toRead().slice(2), ["Two.", "Three."], "also the one that was on its way with sound");
    assert.deepEqual(heard.slice(-5).map((one) => (one as Said).text ?? (one as Said).n), ["Two.", "Two.", "Three.", "Three.", 2]);
    line.close();
  }
});

test("while his voice is still being made, the line isn't blamed for it", () => {
  const { heard } = call({ trip: 60 });
  const socket = last().opens();
  socket.hears({ type: "ready" }, { type: "agent", text: "A long read-back." }, { type: "state", state: "speaking" });
  for (const wait of [100, 2_000, 1_500, 2_500, 3_000]) {
    pass(wait, socket);
    socket.hears(voice(200));
    assert.equal(heard.at(-1) instanceof ArrayBuffer, true, "what is there is heard at once");
  }
  assert.deepEqual(kinds(socket), ["start"], "neither small sound nor none");
});

test("when the sound is given up after a gap, he is told of the words that go with it", () => {
  for (const spoke of [false, true]) {
    const { line, says } = call({ weak: true });
    last().opens().hears({ type: "small" }, { type: "ready" }, { type: "agent", text: "One." }, { type: "state", state: "speaking" }, small(400));
    for (const got of [1, 2, 3]) {
      pass(8_000);
      says("Yes, send it.");
      if (spoke) line.send(new Int16Array(640).buffer);
      last().opens().hears({ type: "line", got }, small(400));
    }
    const said = last().said.slice(1) as Said[];
    assert.equal(said[0].type, "no_sound", "before anything that waited");
    assert.equal(said[0].lost ?? false, spoke);
    assert.ok(!said.some((one) => one instanceof ArrayBuffer));
    line.close();
  }
});

test("two gaps in his voice don't end the sound, and one after the other does", () => {
  call({ weak: true });
  last().opens().hears({ type: "small" }, { type: "ready" }, { type: "agent", text: "A line." }, { type: "state", state: "speaking" }, small(400));
  for (const gap of [1, 2, 3]) {
    pass(8_000);
    last().opens().hears({ type: "line", got: gap }, small(400));
    pass(500, last());
    assert.equal(kinds(last()).includes("no_sound"), gap === 3, `after ${gap}`);
  }
});
