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
  series: SeriesPoint[];
}

export const POLL_MS = 20_000;
export const EASE_MS = 650;

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export function easeOutCubic(t: number): number {
  const clamped = Math.min(1, Math.max(0, t));
  return 1 - (1 - clamped) ** 3;
}

export function interpolate(from: number, to: number, t: number): number {
  if (t >= 1) return to;
  if (t <= 0) return from;
  return from + (to - from) * easeOutCubic(t);
}

export function rateDecimals(value: number): number {
  return Math.abs(value) >= 1000 ? 2 : 4;
}

export function formatRateNumber(value: number, reference = value): string {
  const digits = rateDecimals(reference);
  return value.toLocaleString("en-US", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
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

export function quoteRateText(quote: QuoteView) {
  const { currency, receiveCurrency, rate, deskRate, kind, coin } = quote;
  const line = formatRateLine(currency, receiveCurrency, kind ? deskRate : rate, kind, coin);
  if (!kind) {
    return { headline: line && `Locked payout rate · ${line}`, note: "Fee charged separately" };
  }
  return {
    headline: line,
    note: kind === "send_coin" ? "Coin value" : `Desk rate · ${formatRateNumber(rate)} before fees`,
  };
}

export function formatArrival(etaMinutes: number, fromBank: boolean): string {
  if (fromBank && etaMinutes > 0 && etaMinutes % 1440 === 0) {
    const days = etaMinutes / 1440;
    return `About ${days} business day${days === 1 ? "" : "s"}`;
  }
  return etaMinutes > 0 ? `About ${etaMinutes} min` : "Immediate";
}

export function rateLabel(detail: RateDetail) {
  const { source, provider, series_source, series_provider } = detail;
  const badge = source === "last" ? `LAST ${formatShortDate(detail.as_of)}` : null;
  const notes: string[] = [];
  if (source === "simulated") notes.push("Simulated rate");
  if (provider === "frankfurter") {
    notes.push(source === "last" ? "Frankfurter reference" : "Frankfurter reference checked hourly");
  }
  if (source !== "simulated") notes.push("Moves between updates are simulated");
  if (series_source === "simulated") notes.push("Simulated history");
  if (series_source === "last") notes.push(`History through ${formatShortDate(detail.series_as_of)}`);
  if (series_provider === "frankfurter" && source === "simulated") notes.push("History from Frankfurter");
  if (provider === "coinpaprika" || series_provider === "coinpaprika") notes.push("Powered by CoinPaprika");
  return { badge, text: notes.join(" · ") };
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
    series_source, series_provider, series_as_of } = data;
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
    series_source, series_provider: String(series_provider), series_as_of, series,
  };
}

export interface ChartGeometry {
  pathD: string;
  areaD: string;
  lastPoint: { x: number; y: number };
  ticks: [number, number, number];
  startLabel: string;
  endLabel: string;
  yTop: number;
  yMid: number;
  yBottom: number;
}

export function chartGeometry(
  points: SeriesPoint[],
  currentRate: number | null,
  width = 280,
  height = 76,
  today = points.at(-1)?.date,
): ChartGeometry | null {
  if (points.length < 2 || !today) return null;
  const dates = points.map((pt) => Date.parse(pt.date));
  const values = points.map((pt) => pt.rate);
  if (currentRate !== null && Number.isFinite(currentRate) && currentRate > 0) {
    if (Date.parse(today) > dates[dates.length - 1]) {
      // Preserve Friday's last observation when today has no published rate.
      dates.push(Date.parse(today));
      values.push(currentRate);
    } else {
      values[values.length - 1] = currentRate;
    }
  }
  const rawMin = Math.min(...values);
  const rawMax = Math.max(...values);
  const span = rawMax - rawMin;
  const pad = Math.max(span * 0.18, 10 ** -rateDecimals(rawMax));
  const minVal = rawMin - pad;
  const maxVal = rawMax + pad;
  const range = maxVal - minVal;

  const padTop = 6;
  const padBottom = 6;
  const plotW = width - 4;
  const plotH = height - padTop - padBottom;

  const duration = dates[dates.length - 1] - dates[0];
  if (!Number.isFinite(duration) || duration <= 0) return null;
  const coords = values.map((val, idx) => {
    const x = ((dates[idx] - dates[0]) / duration) * plotW;
    const y = padTop + (1 - (val - minVal) / range) * plotH;
    return { x, y };
  });

  const round1 = (n: number) => Math.round(n * 10) / 10;
  const pathD = coords
    .map((pt, idx) => `${idx === 0 ? "M" : "L"}${round1(pt.x)},${round1(pt.y)}`)
    .join(" ");
  const baseline = round1(height - padBottom);
  const last = coords[coords.length - 1];
  const areaD = `${pathD} L${round1(last.x)},${baseline} L${round1(coords[0].x)},${baseline} Z`;

  return {
    pathD,
    areaD,
    lastPoint: { x: round1(last.x), y: round1(last.y) },
    ticks: [maxVal, (maxVal + minVal) / 2, minVal],
    startLabel: formatShortDate(points[0].date),
    endLabel: "Today",
    yTop: padTop,
    yMid: round1(padTop + plotH / 2),
    yBottom: height - padBottom,
  };
}
