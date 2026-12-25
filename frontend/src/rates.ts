import type { QuoteView } from "./decisions";

export type RateSource = "live" | "last" | "simulated";
export type RateKind = "currency" | "coin";

export interface SeriesPoint {
  date: string;
  rate: number;
}

export interface RateDetail {
  code: string;
  kind: RateKind;
  mid: number;
  desk_buy: number;
  desk_sell: number;
  source: RateSource;
  provider: string;
  as_of: string;
  timestamp: string;
  series_source: RateSource;
  series_provider: string;
  series_as_of: string;
  history_days: number; // How far back there are real values. The server makes up a month at most, and never a year.
  history_coming: boolean; // It's made up, and the real one is on its way.
  series: SeriesPoint[];
}

export const POLL_MS = 20_000;

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const DAY_MS = 86_400_000;

export function rateDecimals(value: number): number {
  return Math.abs(value) >= 1000 ? 2 : 4;
}

function digits(value: number, places: number): string {
  return value.toLocaleString("en-US", { minimumFractionDigits: places, maximumFractionDigits: places });
}

export function formatRateNumber(value: number, reference = value): string {
  return digits(value, rateDecimals(reference));
}

export function formatShortDate(raw: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec((raw ?? "").trim());
  if (match) {
    const monthIndex = Number(match[2]) - 1;
    const day = Number(match[3]);
    if (monthIndex >= 0 && monthIndex < 12 && day >= 1 && day <= 31) {
      return `${day} ${MONTHS[monthIndex]}`;
    }
  }
  const parsed = new Date(raw);
  if (Number.isNaN(parsed.getTime())) return raw;
  return `${parsed.getUTCDate()} ${MONTHS[parsed.getUTCMonth()]}`;
}

/** "25 Nov", and with the year when it isn't this one. */
export function dayText(date: string, today: string): string {
  return formatShortDate(date) + (date.slice(0, 4) === today.slice(0, 4) ? "" : ` ${date.slice(0, 4)}`);
}

/** "Thu 17 Dec". */
export function weekdayText(date: string, today: string): string {
  return date === today ? "Today" : `${WEEKDAYS[new Date(date).getUTCDay()]} ${dayText(date, today)}`;
}

/** One dollar in their money, or a coin in dollars: "3.3891 ILS", "$92,416.27". */
export function valueText(rate: number, { code, kind, mid }: Pick<RateDetail, "code" | "kind" | "mid">): string {
  const figure = formatRateNumber(rate, mid);
  return kind === "coin" ? `$${figure}` : `${figure} ${code}`;
}

export function formatRateLine(
  sendCurrency: string,
  receiveCurrency: string,
  rate: number,
  kind = "",
  coin = "",
): string {
  if (kind && coin) {
    return `1 ${coin} = $${formatRateNumber(rate, rate)}`;
  }
  if (!receiveCurrency) return "";
  return `1 ${sendCurrency || "USD"} = ${formatRateNumber(rate, rate)} ${receiveCurrency}`;
}

/** Reads on from "Arrives". */
export function formatArrival(etaMinutes: number, fromBank: boolean): string {
  if (fromBank && etaMinutes > 0 && etaMinutes % 1440 === 0) {
    const days = etaMinutes / 1440;
    return `in about ${days} business day${days === 1 ? "" : "s"}`;
  }
  return etaMinutes > 0 ? `in about ${etaMinutes} min` : "right away";
}

function validDate(value: unknown): value is string {
  return typeof value === "string" && /^\d{4}-\d\d-\d\d/.test(value) &&
    Number.isFinite(Date.parse(value)) && new Date(value).toISOString().slice(0, 10) === value.slice(0, 10);
}

function positive(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value) && value > 0;
}

function validSource(source: unknown, provider: unknown, expected: string): source is RateSource {
  return source === "simulated" ? provider === "simulator" :
    (source === "live" || source === "last") && provider === expected;
}

export function parseRateDetail(raw: unknown): RateDetail | null {
  if (!raw || typeof raw !== "object") return null;
  const data = raw as Record<string, unknown>;
  const { code, kind, mid, desk_buy, desk_sell, source, provider, as_of, timestamp,
    series_source, series_provider, series_as_of, history_days, history_coming } = data;
  if (typeof code !== "string" || !/^[A-Z]{3,4}$/.test(code) || (kind !== "coin" && kind !== "currency")) return null;
  const expected = kind === "coin" ? "coinpaprika" : "frankfurter";
  if (!positive(mid) || !positive(desk_buy) || !positive(desk_sell) || desk_buy >= mid || desk_sell <= mid ||
      !validSource(source, provider, expected) || !validSource(series_source, series_provider, expected) ||
      !validDate(as_of) || !validDate(timestamp) || !validDate(series_as_of) ||
      data.stale !== (source === "last") || !Array.isArray(data.series)) return null;
  const series: SeriesPoint[] = [];
  for (const point of data.series) {
    if (!point || !validDate(point.date) || !positive(point.rate) || point.date.length !== 10 ||
        point.date > timestamp.slice(0, 10) || point.date <= (series.at(-1)?.date ?? "")) return null;
    series.push({ date: point.date, rate: point.rate });
  }
  if (series.length < 2 || series.length > 366 || series.at(-1)?.date !== series_as_of) return null;
  return {
    code, kind, mid, desk_buy, desk_sell, source, provider: String(provider), as_of, timestamp,
    series_source, series_provider: String(series_provider), series_as_of,
    history_days: positive(history_days) ? history_days : 0, history_coming: history_coming === true, series,
  };
}

/** How far back the graph can go. */
export const RANGES = [
  { days: 7, name: "1 week" },
  { days: 30, name: "1 month" },
  { days: 364, name: "1 year" },
] as const;
export const MONTH = 30;
export const YEAR = 364;

/** For how many days there has been no real value. */
const quietDays = ({ timestamp, series_as_of }: RateDetail) => (Date.parse(timestamp.slice(0, 10)) - Date.parse(series_as_of)) / DAY_MS;

/** The day of the last real value, when it's longer ago than the longest weekend. */
export const stoppedOn = (detail: RateDetail) => (quietDays(detail) > 5 ? detail.series_as_of : "");

/** Only what there are real values for. The first days of a range can be a weekend or a holiday. */
export function rangesOf(detail: RateDetail | null) {
  if (!detail) return [];
  const found = RANGES.filter(({ days }) => quietDays(detail) < days && detail.history_days >= days - Math.max(5, days / 20));
  return found.length > 1 ? found : [];
}

// The outer lines are at least this far from the middle one, as a share of the rate. So a small move looks small.
const LEAST = 0.045;
const FILL = 2 / 3; // The most of the height that the line takes.
const EDGE = 0.8; // How near it may come to the outer lines, from the middle one.
const OFF = 0.3; // How far the middle line may stand from the middle of the rates, for a rounder number.
// The first digit of the step between two lines, and what the middle line is a multiple of when a multiple of the step is too far off.
const STEPS = [[1, 0.5], [2, 1], [3, 1], [5, 1]];

/** Three lines with round numbers, chosen so that the rates lie around the middle one. The lowest never stands under zero. */
export function scaleOf(rates: number[]): { top: number; step: number; ticks: [string, string, string] } {
  const low = Math.min(...rates);
  const high = Math.max(...rates);
  const middle = (low + high) / 2;
  const least = Math.max(middle * LEAST, (high - low) / 2 / FILL);
  for (let power = Math.floor(Math.log10(least)); ; power++) {
    for (const [lead, finer] of STEPS) {
      const step = lead * 10 ** power;
      if (step < least) continue;
      const near = (grid: number) => Math.round(middle / grid) * grid;
      const fits = (centre: number) => centre >= step && high <= centre + EDGE * step && low >= centre - EDGE * step;
      let grid = step;
      let centre = near(step);
      if (Math.abs(middle - centre) > OFF * step || !fits(centre)) {
        grid = finer * 10 ** power;
        centre = near(grid);
      }
      if (!fits(centre)) {
        if (high > (1 + EDGE) * step) continue;
        grid = centre = step; // From zero up: it doubled or more.
      }
      const places = Math.max(0, -Math.floor(Math.log10(grid) + 1e-9));
      const tick = (rate: number) => (Math.abs(rate) < step / 1e6 ? "0" : digits(rate, places));
      return { top: centre + step, step, ticks: [tick(centre + step), tick(centre), tick(centre - step)] };
    }
  }
}

export interface GraphPoint extends SeriesPoint {
  x: number; // Both in percent of the graph.
  y: number;
}

export interface Graph {
  points: GraphPoint[];
  path: string;
  ticks: [string, string, string];
}

/** The last `days` days, a point for each day that has a value, and the rate now as today's. Days without one, such as weekends, keep their room. */
export function graphOf(series: SeriesPoint[], now: number, today: string, days: number): Graph | null {
  const from = new Date(Date.parse(today) - days * DAY_MS).toISOString().slice(0, 10);
  const shown = [...series.filter(({ date }) => date >= from && date < today), { date: today, rate: now }];
  if (shown.length < 2) return null;
  const first = Date.parse(shown[0].date);
  const { top, step, ticks } = scaleOf(shown.map(({ rate }) => rate));
  const points = shown.map(({ date, rate }) => ({
    date, rate,
    x: ((Date.parse(date) - first) / (Date.parse(today) - first)) * 100,
    y: ((top - rate) / (2 * step)) * 100,
  }));
  const path = points.map(({ x, y }, i) => `${i ? "L" : "M"}${x.toFixed(2)} ${y.toFixed(2)}`).join("");
  return { points, path, ticks };
}

/** The point nearest to where the finger is, in percent of the graph. */
export function nearest(points: GraphPoint[], x: number): number {
  let best = 0;
  points.forEach((point, i) => {
    if (Math.abs(point.x - x) < Math.abs(points[best].x - x)) best = i;
  });
  return best;
}

/** For somebody who can't see the line: where it began, where it is now, and how far it went in between. */
export function graphWords({ points }: Graph, detail: RateDetail): string {
  const rates = points.map(({ rate }) => rate);
  const today = detail.timestamp.slice(0, 10);
  const say = (rate: number) => valueText(rate, detail);
  return `From ${say(rates[0])} on ${dayText(points[0].date, today)} to ${say(rates[rates.length - 1])} today. ` +
    `Lowest ${say(Math.min(...rates))}, highest ${say(Math.max(...rates))}.` +
    (stoppedOn(detail) ? ` No values after ${dayText(stoppedOn(detail), today)}.` : "");
}

export const SOURCES = {
  coin: { name: "Powered by CoinPaprika", link: "https://coinpaprika.com" }, // Its terms ask for these words.
  currency: { name: "Frankfurter", link: "https://frankfurter.dev" },
} as const;

/** Where the rate on the card comes from, and what of it is made up. Of a made-up history the graph itself says so. */
export function rateNote(quote: Pick<QuoteView, "kind" | "rateSource" | "rateAsOf">, detail: RateDetail | null) {
  if (!quote.rateSource) return null;
  const madeUp = quote.rateSource === "simulated";
  if (madeUp && (detail?.series_source ?? "simulated") === "simulated") return { source: null, asOf: "", words: "Simulated rate" };
  return {
    source: SOURCES[quote.kind ? "coin" : "currency"],
    asOf: quote.rateSource === "last" ? formatShortDate(quote.rateAsOf) : "",
    words: madeUp ? "today's rate is simulated" : "today's moves are simulated",
  };
}
