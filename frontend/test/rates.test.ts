import assert from "node:assert/strict";
import { test } from "node:test";
import { quoteFromTool } from "../src/decisions.ts";
import {
  chartGeometry,
  easeOutCubic,
  formatArrival,
  formatRateLine,
  formatRateNumber,
  formatShortDate,
  interpolate,
  parseRateDetail,
  quoteRateText,
  rateLabel,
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
  series: [
    { date: "2026-11-21", rate: 3.31 },
    { date: "2026-12-05", rate: 3.34 },
    { date: "2026-12-21", rate: 3.327 },
  ],
};

test("easeOutCubic and interpolate ease smoothly from old to new rate", () => {
  assert.equal(easeOutCubic(-0.2), 0);
  assert.equal(easeOutCubic(0), 0);
  assert.equal(easeOutCubic(0.5), 0.875);
  assert.equal(easeOutCubic(1), 1);
  assert.equal(easeOutCubic(1.5), 1);
  assert.equal(interpolate(3.3, 3.4, 0), 3.3);
  assert.equal(interpolate(3.3, 3.4, 1), 3.4);
  assert.ok(interpolate(3.3, 3.4, 0.5) > 3.38);
});

test("formatRateNumber, formatRateLine, formatShortDate, and formatArrival", () => {
  assert.equal(formatRateNumber(3.327), "3.3270");
  assert.equal(formatRateNumber(98765.4), "98,765.40");
  assert.equal(formatRateLine("USD", "ILS", 3.327), "1 USD = 3.3270 ILS");
  assert.equal(formatRateLine("USD", "USD", 98765.43, "buy_coin", "BTC"), "1 BTC = $98,765.43");
  assert.equal(formatShortDate("2026-12-19"), "19 Dec");
  assert.equal(formatShortDate("2026-11-21"), "21 Nov");
  assert.equal(formatArrival(18, false), "About 18 min");
  assert.equal(formatArrival(0, false), "Immediate");
  assert.equal(formatArrival(4320, true), "About 3 business days");
});

test("parseRateDetail validates payloads and rejects malformed records", () => {
  assert.equal(parseRateDetail(null), null);
  assert.equal(parseRateDetail({ ...SAMPLE_FX, mid: 0 }), null);
  assert.equal(parseRateDetail({ ...SAMPLE_FX, desk_buy: "bad" }), null);

  const parsed = parseRateDetail(SAMPLE_FX);
  assert.ok(parsed);
  assert.equal(parsed.code, "ILS");
  assert.equal(parsed.source, "live");
  assert.equal(parsed.series.length, 3);
  assert.equal(parseRateDetail({ ...SAMPLE_FX, provider: "unexpected" }), null);
  assert.equal(parseRateDetail({ ...SAMPLE_FX, stale: true }), null);
  assert.equal(parseRateDetail({ ...SAMPLE_FX, series: [...SAMPLE_FX.series].reverse() }), null);
  assert.equal(parseRateDetail({ ...SAMPLE_FX, as_of: "2026-11-31" }), null);
});

test("source labels distinguish cached, simulated and real history", () => {
  const fx = parseRateDetail(SAMPLE_FX);
  assert.ok(fx);
  assert.match(rateLabel(fx).text, /Frankfurter reference checked hourly/);
  assert.match(rateLabel(fx).text, /Moves between updates are simulated/);
  const last = parseRateDetail({ ...SAMPLE_FX, source: "last", as_of: "2026-12-18", stale: true });
  assert.ok(last);
  assert.equal(rateLabel(last).badge, "LAST 18 Dec");
  const simulated = parseRateDetail({
    ...SAMPLE_FX, source: "simulated", provider: "simulator",
    series_source: "simulated", series_provider: "simulator",
  });
  assert.ok(simulated);
  assert.equal(rateLabel(simulated).text, "Simulated rate · Simulated history");
  const coin = parseRateDetail({
    ...SAMPLE_FX, code: "BTC", kind: "coin", provider: "coinpaprika",
    series_source: "simulated", series_provider: "simulator",
  });
  assert.ok(coin);
  assert.match(rateLabel(coin).text, /Simulated history · Powered by CoinPaprika/);
  const historyOnly = parseRateDetail({
    ...SAMPLE_FX, code: "BTC", kind: "coin", provider: "simulator", source: "simulated",
    series_provider: "coinpaprika",
  });
  assert.ok(historyOnly);
  assert.match(rateLabel(historyOnly).text, /Simulated rate · Powered by CoinPaprika/);
});

test("the payout headline uses the locked rate applied to the principal", () => {
  const quote = quoteFromTool({ name: "get_quote", result: {
    allowed: true, amount_usd: 1600, fee_usd: 12.40, receive_amount: 5315.36, receive_currency: "ILS",
    eta_minutes: 18, rate: 3.3221, desk_rate: 3.2972,
  } });
  assert.ok(quote);
  assert.deepEqual(quoteRateText(quote), {
    headline: "Locked payout rate · 1 USD = 3.3221 ILS", note: "Fee charged separately",
  });
});

test("the quote event preserves the locked desk price, mid, source and server expiry", () => {
  const quote = quoteFromTool({ name: "get_quote", result: {
    allowed: true, amount_usd: 100, fee_usd: 1.15, receive_amount: 332.70, receive_currency: "ILS",
    eta_minutes: 18, rate: 3.327, desk_rate: 3.302, rate_source: "last",
    rate_as_of: "2026-12-18", expires_at: 1797854490,
  } });
  assert.ok(quote);
  assert.equal(quote.deskRate, 3.302);
  assert.equal(quote.rate, 3.327);
  assert.equal(quote.rateSource, "last");
  assert.equal(quote.rateAsOf, "2026-12-18");
  assert.equal(quote.expiresAt, 1797854490);
  assert.equal(quote.receiveAmount, 332.7);
});

test("weekend chart keeps the Friday observation and appends today's moving mid", () => {
  const geo = chartGeometry([
    { date: "2026-12-16", rate: 3.32 },
    { date: "2026-12-18", rate: 3.31 },
  ], 3.33, 280, 76, "2026-12-20");
  assert.ok(geo);
  assert.match(geo.pathD, /L138,.* L276,/);
});

test("chartGeometry handles moving and flat series cleanly", () => {
  const parsed = parseRateDetail(SAMPLE_FX);
  assert.ok(parsed);
  const geo = chartGeometry(parsed.series, 3.33, 280, 76);
  assert.ok(geo);
  assert.equal(geo.startLabel, "21 Nov");
  assert.equal(geo.endLabel, "Today");
  assert.ok(geo.ticks[0] > geo.ticks[1] && geo.ticks[1] > geo.ticks[2]);
  assert.ok(geo.pathD.startsWith("M0,"));
  assert.ok(geo.areaD.endsWith("Z"));

  const flat = chartGeometry(
    [
      { date: "2026-11-21", rate: 1.0 },
      { date: "2026-12-21", rate: 1.0 },
    ],
    1.0,
  );
  assert.ok(flat);
  assert.ok(Number.isFinite(flat.lastPoint.y));
  assert.equal(chartGeometry([{ date: "2026-12-21", rate: 1.0 }], 1.0), null);
});
