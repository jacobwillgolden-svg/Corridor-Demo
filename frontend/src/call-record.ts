/** What became of each of his lines, for whoever wants to know why one stopped. Only numbers: no word that was said, and nothing about
 * who called. The page shows it after a call, and the server keeps it with the call. */

/** Somebody or something was heard over him. */
export type Stop = {
  /** Seconds of the line he had said by then. */
  at: number;
  /** It went on when he got quieter, or it was gone by then. */
  was: "caller" | "scrap";
  /** How loud the microphone was, how loud it had to be, and how loud he was. */
  level: number;
  limit: number;
  his: number;
  /** How sure the networks were that somebody speaks close by, or -1 without them. */
  sure: number;
  /** Seconds until that was clear. */
  took: number;
  then: "" | "went on" | "cut";
};

export type LineRecord = {
  line: number;
  letters: number;
  /** Seconds: of sound that came for it, of that heard, and from its words to its first sound. */
  came: number;
  heard: number;
  waited: number;
  /** Where the sound came too slowly: how often, and seconds in all. */
  holes: number;
  silent: number;
  stops: Stop[];
  end: "all" | "cut" | "typed" | "hung up" | "sound stopped" | "line lost" | "over";
  /** What the browser said of its sound in the meantime, such as "interrupted", and how often its clock stood still. */
  sound: string;
  stuck: number;
  /** The connection: the last answer to a ping in milliseconds, and the longest time without a word from the server, in seconds. */
  ping: number;
  quiet: number;
};

export type CallRecord = {
  /** Such as "iPhone, iOS 18.6". */
  device: string;
  /** Of the microphone, once it's open: samples a second. */
  mic: number;
  /** The networks that tell the caller from the room: since when they were used, or why they weren't. */
  networks: string;
  lines: LineRecord[];
};

const round = (value: number, by = 100) => Math.round(value * by) / by;

export function deviceOf(agent: string): string {
  const [, kind, version] = /\((iPhone|iPad)[^)]*? OS (\d+_\d+)/.exec(agent) ?? [];
  if (kind) return `${kind}, iOS ${version.replace("_", ".")}, Safari ${/Version\/([\d.]+)/.exec(agent)?.[1] ?? "?"}`;
  const [, android] = /Android (\d+)/.exec(agent) ?? [];
  return android ? `Android ${android}` : /Mac OS X/.test(agent) ? "Mac" : /Windows/.test(agent) ? "Windows" : "a computer";
}

/** `now` in seconds. `done` gets each line as soon as it has ended, so that a call that breaks off is still on record. */
export function callRecord(now: () => number, done: (line: LineRecord) => void) {
  const record: CallRecord = { device: "", mic: 0, networks: "", lines: [] };
  let line: LineRecord | null = null;
  let asked = 0;
  let before = { count: 0, seconds: 0 };
  const start = now();
  let last = start;
  let pinged = 0;

  return {
    record,
    networks(state: string) {
      record.networks = `${state} after ${Math.round(now() - start)} s`;
    },
    /** His next line is on its way. */
    begins(letters: number, holes: { count: number; seconds: number }) {
      if (line) return void (line.letters += letters); // Another sentence of the same answer.
      asked = now();
      before = holes;
      line = {
        line: record.lines.length + 1, letters, came: 0, heard: 0, waited: 0, holes: 0, silent: 0, stops: [], end: "all", sound: "", stuck: 0,
        ping: record.lines.at(-1)?.ping ?? 0, quiet: 0,
      };
    },
    came(seconds: number) {
      if (!line) return;
      if (!line.came) line.waited = round(now() - asked);
      line.came += seconds;
    },
    /** It has ended: `rest` seconds of it were never heard. */
    ends(end: LineRecord["end"], rest: number, holes: { count: number; seconds: number }) {
      if (!line) return;
      const whole = line;
      line = null;
      whole.end = end;
      whole.heard = round(Math.max(0, whole.came - rest));
      whole.came = round(whole.came);
      whole.holes = holes.count - before.count;
      whole.silent = round(holes.seconds - before.seconds);
      whole.quiet = round(whole.quiet);
      if (end !== "all") for (const stop of whole.stops) stop.then ||= "cut";
      record.lines.push(whole);
      done(whole);
    },
    stops(stop: Omit<Stop, "at" | "then">, rest: number) {
      if (!line || line.stops.length >= 20) return;
      const { was, level, limit, his, sure, took } = stop;
      const at = round(Math.max(0, line.came - rest));
      line.stops.push({ at, was, level: round(level), limit: round(Math.min(limit, 99)), his: round(his), sure: round(sure), took: round(took), then: was === "scrap" ? "went on" : "" });
    },
    wentOn() {
      const stop = line?.stops.findLast(({ then }) => !then);
      if (stop) stop.then = "went on";
    },
    sound(state: string) {
      if (line && line.sound.length < 60) line.sound += `${line.sound && ", "}${state}`;
    },
    stuck() {
      if (line) line.stuck += 1;
    },
    /** Something came from the server. */
    message() {
      const at = now();
      if (line) line.quiet = Math.max(line.quiet, at - last);
      last = at;
    },
    ping() {
      pinged ||= now();
    },
    pong() {
      if (line && pinged) line.ping = Math.round((now() - pinged) * 1000);
      pinged = 0;
    },
  };
}

const seconds = (value: number) => `${value.toFixed(1)} s`;
const ENDS: Record<LineRecord["end"], string> = {
  all: "", cut: "The caller had the floor.", typed: "Something was typed or tapped.", "hung up": "The call was ended.", "sound stopped": "The phone had stopped the sound.",
  "line lost": "The connection was gone.", over: "The call was over.",
};

/** One line of his in plain words. */
export function inWords(line: LineRecord): string {
  const went = line.end === "all" ? `All ${seconds(line.came)} heard.` : `${seconds(line.heard)} of ${seconds(line.came)} heard. ${ENDS[line.end]}`;
  const stops = line.stops.map(({ at, was, level, limit, then }) =>
    was === "scrap" ? `A short sound over him after ${seconds(at)}, and he went on (${level} loud, over ${limit}).`
      : `Somebody heard over him after ${seconds(at)} (${level} loud, over ${limit})${then === "went on" ? ", and he went on" : ""}.`);
  const holes = line.holes ? [`${line.holes === 1 ? "A hole" : `${line.holes} holes`} of ${seconds(line.silent)}: his voice came too slowly.`] : [];
  const phone = line.sound ? [`The phone's sound was ${line.sound}.`] : [];
  const stuck = line.stuck ? ["The phone's sound stood still and was started again."] : [];
  return [went, ...stops, ...holes, ...phone, ...stuck].join(" ").trim();
}

/** All of it, to be sent to somebody. */
export function asText({ device, mic, networks, lines }: CallRecord): string {
  const head = `${device}. Microphone ${mic ? `${mic / 1000} kHz` : "off"}. Listening networks: ${networks || "not loaded"}.`;
  return [head, ...lines.map((line) => `${line.line}. ${inWords(line)} First sound after ${seconds(line.waited)}, answer to a ping in ${line.ping} ms, longest silence of the line ${seconds(line.quiet)}.`)].join("\n");
}
