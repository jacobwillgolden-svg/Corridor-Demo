/** A made-up browser on made-up time. The page's own call code runs in it, from the microphone's samples to what it sends.
 *
 * What the clerk says is mixed as a browser would, and comes back into the microphone, so interrupting him is real too.
 * An hour of calls takes about a minute. Nothing here knows how the page tells speech from noise. */
import { readFileSync } from "node:fs";
import { registerHooks } from "node:module";
import { dirname, extname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

export const RATE = 48000; // Of the speaker and of the microphone.
const QUANTUM = 128;
const QUANTUM_MS = (QUANTUM / RATE) * 1000;
const POST_MS = 2; // From the sound's thread to the page's.

// The page's files name each other without ".ts", as its bundler lets them.
registerHooks({
  resolve(what, context, next) {
    if (/^\.\.?\//.test(what) && !extname(what) && /\.ts(\?|$)/.test(context.parentURL ?? "")) return next(`${what}.ts`, context);
    return next(what, context);
  },
});

type Timer = { at: number; order: number; run: () => void; every?: number };

/** Timers of the page, run in order as the sound goes on. */
class Clock {
  now = 0;
  #timers = new Map<number, Timer>();
  #next = 1;
  #soonest = Infinity;

  set = (run: () => void, ms = 0, every?: number) => {
    const at = this.now + Math.max(0, Number(ms) || 0);
    this.#timers.set(this.#next, { at, order: this.#next, run, every });
    this.#soonest = Math.min(this.#soonest, at);
    return this.#next++;
  };
  clear = (timer?: number) => void this.#timers.delete(timer ?? 0);

  /** Whether something ran, so promises need a turn as well. */
  due(): boolean {
    if (this.now < this.#soonest) return false;
    let ran = false;
    for (;;) {
      let first: [number, Timer] | undefined;
      for (const entry of this.#timers) if (entry[1].at <= this.now && (!first || entry[1].at < first[1].at || (entry[1].at === first[1].at && entry[1].order < first[1].order))) first = entry;
      if (!first) break;
      const [name, timer] = first;
      if (timer.every === undefined) this.#timers.delete(name);
      else timer.at += Math.max(1, timer.every);
      timer.run();
      ran = true;
    }
    this.#soonest = Infinity;
    for (const { at } of this.#timers.values()) this.#soonest = Math.min(this.#soonest, at);
    return ran;
  }
}

/** A sound node: everything connected to it, added up, once for each 128 samples. */
class Node {
  sound: Sound;
  inputs = new Set<Node>();
  #at = -1;
  #out = new Float32Array(QUANTUM);
  constructor(sound: Sound) {
    this.sound = sound;
  }
  connect(to: Node) {
    to.inputs.add(this);
    return to;
  }
  disconnect() {
    for (const node of this.sound.nodes) node.inputs.delete(this);
  }
  pull(at: number): Float32Array {
    if (this.#at === at) return this.#out;
    this.#at = at;
    this.#out.fill(0);
    for (const input of this.inputs) {
      const from = input.pull(at);
      for (let i = 0; i < QUANTUM; i++) this.#out[i] += from[i];
    }
    this.work(this.#out, at);
    return this.#out;
  }
  work(_samples: Float32Array, _at: number) {}
}

/** A volume knob that can glide. */
class Level {
  sound: Sound;
  #value = 1;
  #target = 1;
  #from = Infinity;
  #glide = 1;
  constructor(sound: Sound) {
    this.sound = sound;
  }
  get value() {
    const since = this.sound.currentTime - this.#from;
    return since <= 0 ? this.#value : this.#target + (this.#value - this.#target) * Math.exp(-since / this.#glide);
  }
  set value(value: number) {
    this.#value = value;
    this.#from = Infinity;
  }
  setTargetAtTime(target: number, from: number, glide: number) {
    this.#value = this.value;
    [this.#target, this.#from, this.#glide] = [target, from, glide];
  }
  setValueAtTime(value: number) {
    this.value = value;
  }
  linearRampToValueAtTime(value: number) {
    this.value = value;
  }
  cancelScheduledValues() {
    this.#value = this.value;
    this.#from = Infinity;
  }
}

class Gain extends Node {
  gain = new Level(this.sound);
  override work(samples: Float32Array) {
    const by = this.gain.value;
    if (by !== 1) for (let i = 0; i < QUANTUM; i++) samples[i] *= by;
  }
}

class Meter extends Node {
  fftSize = 2048;
  #past = new Float32Array(32768);
  #end = 0;
  override work(samples: Float32Array) {
    for (let i = 0; i < QUANTUM; i++) this.#past[(this.#end + i) & 32767] = samples[i];
    this.#end += QUANTUM;
  }
  getFloatTimeDomainData(into: Float32Array) {
    for (let i = 0; i < into.length; i++) into[i] = this.#past[(this.#end - into.length + i) & 32767] || 0;
  }
  getByteTimeDomainData(into: Uint8Array) {
    for (let i = 0; i < into.length; i++) into[i] = Math.max(0, Math.min(255, Math.floor(128 * (1 + (this.#past[(this.#end - into.length + i) & 32767] || 0)))));
  }
}

class Player extends Node {
  buffer: { samples: Float32Array; sampleRate: number } | null = null;
  onended: (() => void) | null = null;
  #start = Infinity;
  #stop = Infinity;
  #record: Played | null = null;
  start(at = 0) {
    this.#start = Math.max(at, this.sound.currentTime);
    if (this.buffer) this.sound.world.played.push((this.#record = { samples: this.buffer.samples, rate: this.buffer.sampleRate, from: this.#start, to: Infinity }));
  }
  stop(at = 0) {
    this.#stop = Math.min(this.#stop, Math.max(at, this.sound.currentTime));
    if (this.#record) this.#record.to = Math.max(this.#record.from, this.#stop);
  }
  override work(samples: Float32Array, at: number) {
    if (!this.buffer || this.#start === Infinity) return;
    const { samples: from, sampleRate } = this.buffer;
    const step = sampleRate / RATE;
    const first = (at / RATE - this.#start) * sampleRate;
    const end = Math.min(from.length - 1, (this.#stop - this.#start) * sampleRate);
    for (let i = 0; i < QUANTUM; i++) {
      const where = first + i * step;
      if (where < 0 || where >= end) continue;
      const whole = Math.floor(where);
      samples[i] += from[whole] + (from[whole + 1] - from[whole]) * (where - whole);
    }
    if (first + QUANTUM * step < end) return;
    this.#start = Infinity;
    this.disconnect();
    this.sound.nodes.delete(this);
    const ended = this.onended;
    if (ended) this.sound.clock.set(ended, POST_MS);
  }
}

class Microphone extends Node {
  override work(samples: Float32Array) {
    samples.set(this.sound.every === 1 ? this.sound.world.microphone : this.sound.world.slower(this.sound.every));
  }
}

type Port = { onmessage: ((event: { data: unknown }) => void) | null; postMessage: (data: unknown, moved?: unknown) => void; start(): void; close(): void };

/** Two ends of a line between threads. `at` says when what one end sends is there. */
function ports(clock: Clock): [Port, Port] {
  const ends: Port[] = [0, 1].map((end) => ({
    onmessage: null,
    postMessage: (data) => {
      const copy = data && typeof data === "object" ? { ...data } : data;
      clock.set(() => ends[1 - end].onmessage?.({ data: copy }), POST_MS);
    },
    start() {},
    close() {},
  }));
  return ends as [Port, Port];
}

class Worklet extends Node {
  port: Port;
  #processor: { process(inputs: Float32Array[][], outputs: Float32Array[][], given: object): boolean };
  constructor(sound: Sound, name: string, options: object = {}) {
    super(sound);
    const [here, there] = ports(sound.clock);
    this.port = here;
    Worklet.nextPort = there;
    const Processor = sound.processors.get(name);
    if (!Processor) throw new Error(`no worklet called ${name}`);
    this.#processor = new Processor(options);
    sound.worklets.add(this);
  }
  static nextPort: Port;
  override work(samples: Float32Array) {
    const input = samples.slice();
    samples.fill(0);
    this.#processor.process([this.inputs.size ? [input] : []], [[samples]], {});
  }
}

class Sound {
  sampleRate: number;
  /** Its 128 samples last so many times as long as the speaker's. */
  every: number;
  state = "running";
  outputLatency = 0;
  clock: Clock;
  world: World;
  nodes = new Set<Node>();
  worklets = new Set<Worklet>();
  processors = new Map<string, new (options: object) => { process(): boolean }>();
  destination: Node;
  constructor(world: World, sampleRate = RATE) {
    if (RATE % sampleRate) throw new Error("not here");
    this.sampleRate = sampleRate;
    this.every = RATE / sampleRate;
    this.world = world;
    this.clock = world.clock;
    this.outputLatency = world.late;
    this.destination = this.#keep(new Node(this));
    world.sounds.add(this);
  }
  #keep<T extends Node>(node: T): T {
    this.nodes.add(node);
    return node;
  }
  get currentTime() {
    return this.world.at / RATE;
  }
  audioWorklet = {
    addModule: async (url: string) => {
      const code = readFileSync(url.startsWith("file:") ? fileURLToPath(url) : join(this.world.page, "public", url), "utf8");
      const Base = class {
        port = Worklet.nextPort;
      };
      new Function("sampleRate", "AudioWorkletProcessor", "registerProcessor", code)(this.sampleRate, Base, (name: string, Processor: never) => this.processors.set(name, Processor));
    },
  };
  createBuffer = (_channels: number, length: number, sampleRate: number) => {
    const samples = new Float32Array(length);
    return { samples, sampleRate, length, duration: length / sampleRate, getChannelData: () => samples };
  };
  createBufferSource = () => this.#keep(new Player(this));
  createGain = () => this.#keep(new Gain(this));
  createAnalyser = () => this.#keep(new Meter(this));
  createMediaStreamSource = () => this.#keep(new Microphone(this));
  addWorklet = (node: Worklet) => this.#keep(node);
  resume = async () => undefined;
  suspend = async () => undefined;
  addEventListener() {}
  removeEventListener() {}
  close = async () => {
    this.state = "closed";
    this.world.sounds.delete(this);
  };
}

/** One piece of sound that was put into the speaker's queue. `to` is when it was stopped, if it was. */
export type Played = { samples: Float32Array; rate: number; from: number; to: number };

export type Room = {
  /** 128 samples of what is in the air at the microphone without the clerk, from sample `at` on. */
  air: (at: number, into: Float32Array) => void;
  /** How much of the clerk's own voice comes back, 0 to 1, and how many seconds later. */
  echo: number;
  echoLate: number;
  /** What the browser says of its speaker's delay: a third of a second over Bluetooth. */
  late?: number;
  /** Seconds until something the page fetches is there. */
  fetches?: number;
  /** Whether the page is busy with something else just now, such as drawing. The sound goes on, and what it is told waits. */
  busy?: (seconds: number) => boolean;
};

export type Desk = {
  /** What the page sends: JSON as an object, or sound. */
  hears: (message: Record<string, unknown> | ArrayBuffer) => void;
};

/** One page with one call. Give it the folder of the page's code: another version of it is another folder. */
export class World {
  clock = new Clock();
  at = 0; // Samples since the start.
  sounds = new Set<Sound>();
  microphone = new Float32Array(QUANTUM);
  page: string;
  room: Room;
  late: number;
  desk: Desk = { hears: () => undefined };
  /** Everything he said, piece by piece. */
  played: Played[] = [];
  /** How many messages the page has sent. One that can take up a broken connection wants to know with each pong. */
  taken = 0;
  #speaker: Float32Array;
  #line: { onmessage?: (event: { data: unknown }) => void } | null = null;
  #loading: Promise<unknown> | null = null; // Code that the page has asked for. No time goes by until it's there.
  #taken = new Float32Array(4096); // The latest of the microphone.

  constructor(page: string, room: Room) {
    this.page = page;
    this.room = room;
    this.late = room.late ?? 0;
    this.#speaker = new Float32Array(1 << 17);
  }

  get seconds() {
    return this.at / RATE;
  }

  /** The microphone for a sound with a lower rate: its next 128 samples, with nothing above half that rate in them. */
  slower(every: number): Float32Array {
    const reach = 16 * every;
    const cut = 0.46 / every;
    const newest = this.#taken.length - 1;
    return Float32Array.from({ length: QUANTUM }, (_, i) => {
      const middle = newest - reach - (QUANTUM - 1 - i) * every;
      let sum = 0;
      for (let k = -reach; k <= reach; k++) {
        const wave = k === 0 ? 2 * cut : Math.sin(2 * Math.PI * cut * k) / (Math.PI * k);
        sum += this.#taken[middle + k] * wave * (0.5 + 0.5 * Math.cos((Math.PI * k) / reach));
      }
      return sum;
    });
  }

  /** The server says something to the page. */
  says(message: Record<string, unknown> | ArrayBuffer) {
    this.clock.set(() => this.#line?.onmessage?.({ data: message instanceof ArrayBuffer ? message : JSON.stringify(message) }));
  }

  #install() {
    const world = this;
    const { clock } = this;
    const put = (name: string, value: unknown) => Object.defineProperty(globalThis, name, { value, configurable: true, writable: true });
    const target = { addEventListener() {}, removeEventListener() {} };
    put("setTimeout", (run: () => void, ms?: number) => clock.set(run, ms));
    put("setInterval", (run: () => void, ms?: number) => clock.set(run, ms, ms ?? 0));
    put("clearTimeout", clock.clear);
    put("clearInterval", clock.clear);
    put("requestAnimationFrame", (run: (now: number) => void) => clock.set(() => run(clock.now), 1000 / 60));
    put("cancelAnimationFrame", clock.clear);
    put("performance", { now: () => clock.now, mark() {}, measure() {}, getEntriesByType: () => [] });
    put("location", { protocol: "https:", host: "page", href: "https://page/" });
    put("document", { ...target, hidden: false, visibilityState: "visible" });
    put("window", Object.assign(globalThis, target));
    const track = { ...target, stop() {}, getSettings: () => ({ sampleRate: RATE }), getCapabilities: () => ({}), applyConstraints: async () => undefined, label: "", readyState: "live", muted: false };
    const stream = { getTracks: () => [track], getAudioTracks: () => [track] };
    put("navigator", { mediaDevices: { ...target, getUserMedia: async () => stream, getSupportedConstraints: () => ({}), enumerateDevices: async () => [] }, hardwareConcurrency: 4, userAgent: "bench" });
    put("AudioContext", class {
      constructor(options?: { sampleRate?: number }) {
        return new Sound(world, options?.sampleRate) as never;
      }
    });
    put("AudioWorkletNode", class {
      constructor(sound: Sound, name: string, options?: object) {
        return sound.addWorklet(new Worklet(sound, name, options)) as never;
      }
    });
    put("fetch", async (url: string | URL) => {
      const path = String(url).startsWith("file:") ? fileURLToPath(String(url)) : join(this.page, "public", new URL(String(url), "https://page/").pathname);
      const bytes = readFileSync(path);
      await new Promise<void>((there) => clock.set(there, 1000 * (this.room.fetches ?? 2)));
      return { ok: true, status: 200, arrayBuffer: async () => bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.length), json: async () => JSON.parse(bytes.toString("utf8")) };
    });
    // A worker's code runs on the same thread here, in a scope of its own.
    put("Worker", class {
      onmessage: ((event: { data: unknown }) => void) | null = null;
      onerror: ((event: unknown) => void) | null = null;
      #scope: Record<string, unknown>;
      #early: unknown[] = [];
      #open = true;
      constructor(url: string | URL) {
        const scope: Record<string, unknown> = { onmessage: null, close: () => undefined };
        scope.postMessage = (data: unknown) => clock.set(() => this.#open && this.onmessage?.({ data }), POST_MS);
        this.#scope = scope;
        world.#loading = world.#load(String(url), scope).then(
          () => this.#early.splice(0).forEach((data) => (scope.onmessage as (event: object) => void)?.({ data })),
          (cause) => this.onerror?.(cause),
        );
      }
      postMessage(data: unknown) {
        clock.set(() => {
          if (!this.#open) return;
          if (this.#scope.onmessage) (this.#scope.onmessage as (event: object) => void)({ data });
          else this.#early.push(data);
        }, POST_MS);
      }
      addEventListener(kind: string, run: never) {
        (this as Record<string, unknown>)[`on${kind}`] = run;
      }
      terminate() {
        this.#open = false;
      }
    });
    put("WebSocket", class {
      static CONNECTING = 0;
      static OPEN = 1;
      readyState = 0;
      onopen?: () => void;
      onmessage?: (event: { data: unknown }) => void;
      onclose?: () => void;
      constructor() {
        world.#line = this;
        clock.set(() => {
          this.readyState = 1;
          this.onopen?.();
        }, 5);
      }
      send(data: string | ArrayBuffer) {
        const message = typeof data === "string" ? (JSON.parse(data) as Record<string, unknown>) : data.slice(0);
        clock.set(() => {
          if (message instanceof ArrayBuffer || !["start", "ping"].includes(String(message.type))) world.taken += 1;
          world.desk.hears(message);
        });
      }
      close() {
        this.readyState = 3;
      }
    });
  }

  async #load(url: string, scope: Record<string, unknown>) {
    const file = url.startsWith("file:") ? url : pathToFileURL(join(this.page, "public", url)).href;
    const code = await import(file);
    code.work(scope); // The page's workers put their code in `work`, which takes the scope it runs in.
  }

  /** The page's own call code, in this world. */
  async open(): Promise<{ startCall: (events: object, talk?: boolean) => { sendText(text: string): void; end(): void; micAgain(): void } }> {
    this.#install();
    return import(pathToFileURL(join(this.page, "src/live.ts")).href);
  }

  /** 2.7 ms go by. */
  async step() {
    this.at += QUANTUM;
    this.clock.now += QUANTUM_MS;
    const { echo, echoLate } = this.room;
    this.room.air(this.at, this.microphone);
    const mask = this.#speaker.length - 1;
    if (echo > 0) {
      const from = this.at - Math.round(echoLate * RATE);
      for (let i = 0; i < QUANTUM; i++) this.microphone[i] += echo * this.#speaker[(from + i) & mask];
    }
    for (let i = 0; i < QUANTUM; i++) this.microphone[i] = Math.max(-1, Math.min(1, this.microphone[i]));
    this.#taken.copyWithin(0, QUANTUM);
    this.#taken.set(this.microphone, this.#taken.length - QUANTUM);
    const out = new Float32Array(QUANTUM);
    for (const sound of this.sounds) {
      if ((this.at / QUANTUM) % sound.every) continue;
      const from = sound.destination.pull(this.at);
      if (sound.every === 1) for (let i = 0; i < QUANTUM; i++) out[i] += from[i]; // The microphone's own says nothing.
    }
    for (let i = 0; i < QUANTUM; i++) this.#speaker[(this.at + i) & mask] = out[i];
    if (!this.room.busy?.(this.seconds) && this.clock.due()) await new Promise<void>((done) => setImmediate(done));
    if (this.#loading) {
      await this.#loading;
      this.#loading = null;
    }
  }
}

export const PAGE = join(dirname(fileURLToPath(import.meta.url)), "../../frontend");
