import assert from "node:assert/strict";
import { test } from "node:test";
import { quoteFromTool } from "../src/decisions.ts";
import {
  dayText,
  formatArrival,
  formatRateLine,
  formatRateNumber,
  formatShortDate,
  graphOf,
  graphWords,
  MONTH,
  nearest,
  parseRateDetail,
  rangesOf,
  rateNote,
  scaleOf,
  stoppedOn,
  valueText,
  weekdayText,
  YEAR,
  type RateDetail,
} from "../src/rates.ts";

const SAMPLE_FX = {
  code: "ILS",
  kind: "currency",
  unit: "ILS/USD",
  mid: 3.327,
  anchor: 3.327,
  desk_buy: 3.302,
  desk_sell: 3.352,
  bid: 3.302,
  ask: 3.352,
  fee_bps: 75,
  source: "live",
  provider: "frankfurter",
  as_of: "2026-12-21",
  stale: false,
  simulated: false,
  timestamp: "2026-12-21T12:00:00+00:00",
  interval_seconds: 20,
  series_source: "live",
  series_provider: "frankfurter",
  series_as_of: "2026-12-21",
  history_days: 363,
  series: [
    { date: "2026-11-21", rate: 3.31 },
    { date: "2026-12-05", rate: 3.34 },
    { date: "2026-12-21", rate: 3.327 },
  ],
};

function detailOf(change: Record<string, unknown> = {}): RateDetail {
  const detail = parseRateDetail({ ...SAMPLE_FX, ...change });
  assert.ok(detail);
  return detail;
}

/** A value for each of the last `days` days, today included. */
function daily(days: number, rate: (back: number) => number, today = "2026-12-25") {
  return Array.from({ length: days + 1 }, (_, i) => ({
    date: new Date(Date.parse(today) - (days - i) * 86_400_000).toISOString().slice(0, 10), rate: rate(days - i),
  }));
}

test("formatRateNumber, formatRateLine, formatShortDate, and formatArrival", () => {
  assert.equal(formatRateNumber(3.327), "3.3270");
  assert.equal(formatRateNumber(98765.4), "98,765.40");
  assert.equal(formatRateLine("USD", "ILS", 3.327), "1 USD = 3.3270 ILS");
  assert.equal(formatRateLine("USD", "USD", 98765.43, "buy_coin", "BTC"), "1 BTC = $98,765.43");
  assert.equal(formatShortDate("2026-12-19"), "19 Dec");
  assert.equal(formatShortDate("2026-11-21"), "21 Nov");
  assert.equal(formatArrival(18, false), "in about 18 min");
  assert.equal(formatArrival(0, false), "right away");
  assert.equal(formatArrival(4320, true), "in about 3 business days");
});

test("a day and its value read as they stand above the graph", () => {
  const today = "2026-12-25";
  assert.equal(weekdayText("2026-12-17", today), "Thu 17 Dec");
  assert.equal(weekdayText(today, today), "Today");
  assert.equal(weekdayText("2025-12-26", today), "Fri 26 Dec 2025", "last year's December isn't this one's");
  assert.equal(dayText("2026-11-25", today), "25 Nov");
  assert.equal(valueText(3.3891, { code: "ILS", kind: "currency", mid: 3.2984 }), "3.3891 ILS");
  assert.equal(valueText(92416.273, { code: "BTC", kind: "coin", mid: 92000 }), "$92,416.27");
  assert.equal(valueText(999.5, { code: "ARS", kind: "currency", mid: 1450 }), "999.50 ARS", "as many places as today's");
});

test("parseRateDetail validates payloads and rejects malformed records", () => {
  assert.equal(parseRateDetail(null), null);
  assert.equal(parseRateDetail({ ...SAMPLE_FX, mid: 0 }), null);
  assert.equal(parseRateDetail({ ...SAMPLE_FX, desk_buy: "bad" }), null);

  const parsed = parseRateDetail(SAMPLE_FX);
  assert.ok(parsed);
  assert.equal(parsed.code, "ILS");
  assert.equal(parsed.series.length, 3);
  assert.equal(parsed.history_days, 363);
  assert.equal(parseRateDetail({ ...SAMPLE_FX, provider: "unexpected" }), null);
  assert.equal(parseRateDetail({ ...SAMPLE_FX, stale: true }), null);
  assert.equal(parseRateDetail({ ...SAMPLE_FX, series: [...SAMPLE_FX.series].reverse() }), null);
  assert.equal(parseRateDetail({ ...SAMPLE_FX, as_of: "2026-11-31" }), null);
  assert.equal(parseRateDetail({ ...SAMPLE_FX, history_days: "all" })?.history_days, 0);
  const year = daily(YEAR, () => 3.3, "2026-12-21");
  assert.equal(parseRateDetail({ ...SAMPLE_FX, series: year })?.series.length, YEAR + 1);
  assert.equal(parseRateDetail({ ...SAMPLE_FX, series: daily(400, () => 3.3, "2026-12-21") }), null);
});

test("the three lines have round numbers, and the rates lie around the middle one", () => {
  const cases: [string, number, number, string][] = [
    ["shekels", 3.2702, 3.3891, "3.5 3.3 3.1"],
    ["euros", 0.851, 0.868, "0.90 0.85 0.80"],
    ["yen", 147, 154, "160 150 140"],
    ["rupees", 83.1, 83.9, "90 85 80"],
    ["Philippine pesos", 57.2, 59.1, "65 60 55"],
    ["lira", 45.4, 46.6, "50 45 40"],
    ["pesos", 4020, 4230, "4,300 4,100 3,900"],
    ["dong", 25_980, 26_040, "28,000 26,000 24,000"],
    ["balboas", 1, 1, "1.05 1.00 0.95"],
    ["USDT", 0.9991, 1.0011, "1.05 1.00 0.95"],
    ["a month of bitcoin", 84_000, 97_200, "100,000 90,000 80,000"],
    ["a year of bitcoin", 61_000, 126_000, "150,000 100,000 50,000"],
    ["a month of ether", 2890, 3320, "3,500 3,000 2,500"],
    ["a year of ether", 1500, 4900, "6,000 3,000 0"],
  ];
  for (const [what, low, high, ticks] of cases) assert.equal(scaleOf([low, high]).ticks.join(" "), ticks, what);
});

test("whatever the rates are, the line keeps a third of the height free and its middle near the middle", () => {
  let seed = 7;
  const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  for (let i = 0; i < 20_000; i++) {
    const low = 0.1 * 10 ** (random() * 7);
    const high = low * (1 + random() ** 3 * 2);
    const { top, step, ticks } = scaleOf([low, high]);
    const said = `${low} to ${high}: ${ticks.join(" ")}`;
    const share = (rate: number) => (top - rate) / (2 * step);
    assert.ok(share(low) - share(high) <= 2 / 3 + 1e-9, `it fills the height: ${said}`);
    if (ticks[2] !== "0") assert.ok(Math.abs(share((low + high) / 2) - 0.5) <= 0.25 + 1e-9, `it lies at the edge: ${said}`);
    assert.equal(new Set(ticks).size, 3, said);
    const digits = ticks.map((tick) => Number(tick.replace(/\D/g, "").replace(/0+$/, "")));
    assert.ok(digits.every((figure) => figure < 100 || figure % 5 === 0), `not round: ${said}`);
  }
  assert.equal(scaleOf([0.1, 10]).ticks.join(" "), "20 10 0", "never below nothing");
});

test("a small move looks small: a stablecoin stays on its line, and a shekel's month takes a third of the height", () => {
  const heights = (rates: number[]) => {
    const graph = graphOf(daily(MONTH, (back) => rates[back % rates.length]), rates[0], "2026-12-25", MONTH)!;
    const ys = graph.points.map(({ y }) => y);
    return { from: Math.min(...ys), to: Math.max(...ys) };
  };
  const coin = heights([0.9998, 0.999, 1.0004, 0.9981]);
  assert.ok(coin.from > 49 && coin.to < 52, JSON.stringify(coin));
  const shekel = heights([3.2984, 3.2702, 3.3891]);
  assert.ok(shekel.to - shekel.from > 25 && shekel.to - shekel.from < 35, JSON.stringify(shekel));
});

test("the graph has a point for each day of its range, and ends today at the rate now", () => {
  const year = daily(YEAR, (back) => 3.3 + back / 10_000);
  for (const [days, first] of [[7, "2026-12-18"], [MONTH, "2026-11-25"], [YEAR, "2025-12-26"]] as const) {
    const graph = graphOf(year, 3.2984, "2026-12-25", days);
    assert.ok(graph);
    assert.equal(graph.points.length, days + 1);
    assert.deepEqual([graph.points[0].date, graph.points[0].x], [first, 0]);
    assert.deepEqual([graph.points.at(-1)?.date, graph.points.at(-1)?.x, graph.points.at(-1)?.rate], ["2026-12-25", 100, 3.2984]);
    assert.match(graph.path, /^M0\.00 [\d.]+(L[\d.]+ [\d.]+)+$/);
    assert.equal(graph.path.split("L").length, days + 1);
  }
});

test("a weekend keeps Friday's value and its own room, and today's rate stands at its end", () => {
  const graph = graphOf([{ date: "2026-12-16", rate: 3.32 }, { date: "2026-12-18", rate: 3.31 }], 3.33, "2026-12-20", MONTH);
  assert.ok(graph);
  assert.deepEqual(graph.points.map(({ date, rate, x }) => [date, rate, x]), [["2026-12-16", 3.32, 0], ["2026-12-18", 3.31, 50], ["2026-12-20", 3.33, 100]]);
  assert.equal(graphOf([{ date: "2026-12-20", rate: 3.32 }], 3.33, "2026-12-20", MONTH), null, "one day is no line");
});

test("the finger finds the nearest day", () => {
  const { points } = graphOf(daily(MONTH, () => 1), 1, "2026-12-25", MONTH)!;
  assert.equal(points[nearest(points, 73.4)].date, "2026-12-17");
  assert.equal(nearest(points, -20), 0);
  assert.equal(nearest(points, 140), MONTH);
});

test("a week, a month and a year can be chosen only where there are real values for them", () => {
  const names = (history_days: number) => rangesOf(detailOf({ history_days })).map(({ name }) => name).join(", ");
  assert.equal(names(364), "1 week, 1 month, 1 year");
  assert.equal(names(360), "1 week, 1 month, 1 year", "the first days of the year were holidays");
  assert.equal(names(30), "1 week, 1 month");
  assert.equal(names(27), "1 week, 1 month");
  assert.equal(names(0), "", "made up, so there is no choice");
  assert.deepEqual(rangesOf(null), []);
});

test("a history that stopped says until when it goes, and offers no week without a value", () => {
  const stopped = (series_as_of: string) => detailOf({ history_days: 364, series_source: "last", series_as_of, series: [{ date: "2026-11-21", rate: 3.31 }, { date: series_as_of, rate: 3.34 }] });
  const names = (detail: RateDetail) => rangesOf(detail).map(({ name }) => name).join(", ");
  const [easter, weekAgo, month] = [stopped("2026-12-16"), stopped("2026-12-15"), stopped("2026-12-08")]; // It's the 21st.
  assert.deepEqual([easter, weekAgo, month].map(stoppedOn), ["", "2026-12-15", "2026-12-08"]);
  assert.deepEqual([easter, weekAgo, month].map(names), ["1 week, 1 month, 1 year", "1 week, 1 month, 1 year", "1 month, 1 year"]);
  assert.match(graphWords(graphOf(month.series, month.mid, "2026-12-21", MONTH)!, month), / today\. .* No values after 8 Dec\.$/);
});

test("somebody who can't see the line hears where it began, where it is and how far it went", () => {
  const detail = detailOf();
  const graph = graphOf(detail.series, detail.mid, "2026-12-21", MONTH);
  assert.ok(graph);
  assert.equal(graphWords(graph, detail), "From 3.3100 ILS on 21 Nov to 3.3270 ILS today. Lowest 3.3100 ILS, highest 3.3400 ILS.");
});

test("the note names the source once, and what is made up", () => {
  const made = { series_source: "simulated", series_provider: "simulator", history_days: 0 };
  const said = (rateSource: string, kind: "" | "buy_coin", detail: RateDetail | null) => {
    const note = rateNote({ kind, rateSource, rateAsOf: "2026-12-18" }, detail);
    return note && [note.source?.name, note.asOf, note.words].filter(Boolean).join(" | ");
  };
  const coin = { code: "BTC", kind: "coin", provider: "coinpaprika", series_provider: "coinpaprika" };
  assert.equal(said("live", "", detailOf()), "Frankfurter | today's moves are simulated");
  assert.equal(said("last", "", detailOf()), "Frankfurter | 18 Dec | today's moves are simulated");
  assert.equal(said("live", "buy_coin", detailOf(coin)), "Powered by CoinPaprika | today's moves are simulated");
  assert.equal(said("simulated", "buy_coin", detailOf(coin)), "Powered by CoinPaprika | today's rate is simulated");
  // The same before the graph has come, when its history is made up, and when none comes: the line under the rate never grows.
  for (const detail of [null, detailOf(made)]) {
    assert.equal(said("live", "", detail), "Frankfurter | today's moves are simulated");
    assert.equal(said("simulated", "", detail), "Simulated rate");
  }
  assert.equal(said("", "", detailOf()), null);
});

test("the quote event keeps the locked rate, its source and the server's expiry", () => {
  const quote = quoteFromTool({ name: "get_quote", result: {
    allowed: true, amount_usd: 100, fee_usd: 1.15, receive_amount: 332.70, receive_currency: "ILS",
    eta_minutes: 18, rate: 3.327, desk_rate: 3.302, rate_source: "last",
    rate_as_of: "2026-12-18", expires_at: 1797854490,
  } });
  assert.ok(quote);
  assert.equal(quote.rate, 3.327);
  assert.equal(quote.rateSource, "last");
  assert.equal(quote.rateAsOf, "2026-12-18");
  assert.equal(quote.expiresAt, 1797854490);
  assert.equal(quote.receiveAmount, 332.7);
});
