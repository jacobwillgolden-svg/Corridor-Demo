import type { CallRecord, LineRecord } from "../call-record.ts";

const SLOW = 1; // Seconds, from here on they are worth a word.
const seconds = (value: number) => `${value.toFixed(1)} s`;
const ENDS: Record<LineRecord["end"], string> = {
  all: "", cut: "The caller had the floor.", typed: "Something was typed or tapped.", "hung up": "The call was ended.", "sound stopped": "The phone had stopped the sound.",
  "line lost": "The connection was gone.", over: "The call was over.",
};

/** One line of his in plain words. */
export function inWords(line: LineRecord): string {
  const much = line.came ? `${line.end === "all" ? "All" : `${seconds(line.heard)} of`} ${seconds(line.came)} heard.` : line.written ? "" : "No sound of it came.";
  const written = line.written ? [line.came ? "The rest had no voice and was only written." : "It had no voice and was only written."] : [];
  const stops = line.stops.map(({ at, was, level, limit, held, then }) =>
    was === "scrap" ? `A short sound over him after ${seconds(at)}, and he went on (${level} loud, over ${limit}).`
      : `Somebody heard over him after ${seconds(at)} (${level} loud, over ${limit})${then === "went on" ? `, and he went on ${seconds(held)} later` : ""}.`);
  const slow = [line.waited, line.gap].some((wait) => wait > SLOW) ? [`First sound after ${seconds(line.waited)}, longest wait for more ${seconds(line.gap)}.`] : [];
  const holes = line.holes ? [`${line.holes === 1 ? "A hole" : `${line.holes} holes`} of ${seconds(line.silent)}: his voice came too slowly.`] : [];
  const phone = line.sound ? [`The phone's sound was ${line.sound}.`] : [];
  const stuck = line.stuck ? ["The phone's sound stood still and was started again."] : [];
  return [much, ENDS[line.end], ...written, ...stops, ...holes, ...slow, ...phone, ...stuck].filter(Boolean).join(" ");
}

/** Which phone it was, and whether it listened with the networks. */
export const aboutIt = ({ device, mic, networks }: CallRecord) => `${device}. Microphone ${mic ? `${mic / 1000} kHz` : "off"}. Listening networks: ${networks || "not loaded"}.`;

/** All that stands on the page, to be sent to somebody. */
export const asText = (record: CallRecord) => [aboutIt(record), ...record.lines.map((line) => `${line.line}. ${inWords(line)}`)].join("\n");
