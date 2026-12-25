// From frontend/: npm run test:page
import assert from "node:assert/strict";
import { inBrowser, part, pause, RATES, says, settles, startCall, type Page } from "./page.ts";

type Open = Parameters<Parameters<typeof inBrowser>[1]>[0];
type Visit = NonNullable<Parameters<Open>[0]>;

const COIN = { ...RATES, code: "USDT", kind: "coin", provider: "coinpaprika", series_provider: "coinpaprika", mid: 0.9998 };
const COIN_QUOTE = {
  allowed: true, kind: "send_coin", coin: "USDT", coin_amount: 100, amount_usd: 99.98, fee_usd: 1, rate: 0.9998, desk_rate: 0.9998, receive_amount: 99.98,
  receive_currency: "USD", eta_minutes: 2, network: "Tron", route: "Tron network", routes: 1, keeps: 99, rate_source: "live", rate_as_of: "2026-11-30T11:55:00Z",
};
const YEAR = {
  ...RATES, history_days: 364,
  series: Array.from({ length: 365 }, (_, day) => ({ date: new Date(Date.parse("2025-12-01") + day * 86_400_000).toISOString().slice(0, 10), rate: 1 })),
};

const graphThere = () => (document.querySelector(".rate-dot") ? "" : "no graph");

/** Until the card has slid in, and the window has followed it. */
async function standsStill(page: Page) {
  await page.evaluate(async () => {
    for (const what of [".call-panel", ".quote"]) for (const slide of document.querySelector(what)!.getAnimations()) await slide.finished;
  });
  const top = () => Math.round(document.querySelector(".quote")!.getBoundingClientRect().top);
  let now = await page.evaluate(top);
  for (let before = NaN; before !== now; ) {
    before = now;
    await pause(200);
    now = await page.evaluate(top);
  }
}

/** A call at the read-back. */
async function atTheReadBack(open: Open, visit: Visit = {}, there = graphThere): Promise<Page> {
  const page = await open(visit);
  await startCall(page);
  await says(page, [...part(0), ...part(1), ...part(2)]);
  await settles(page, there);
  await standsStill(page);
  return page;
}

/** What stands above the graph, what a screen reader says, how far along the dot is, in percent, and whether the rest of the line is grey. */
const shown = () => {
  const middle = (what: string) => document.querySelector(what)!.getBoundingClientRect();
  const [dot, plot] = [middle(".rate-dot"), middle(".rate-plot")];
  return {
    pill: document.querySelector(".rate-pill")?.textContent ?? "",
    told: document.querySelector(".rate-plot input")!.getAttribute("aria-valuetext"),
    at: Math.round(((dot.x + dot.width / 2 - plot.x) / plot.width) * 100),
    grey: getComputedStyle(document.querySelector(".rate-after")!).visibility === "visible",
  };
};

/** One finger, by shares of the graph's width and height. */
const finger = (steps: [type: string, x: number, y: number][]) => {
  const plot = document.querySelector(".rate-plot")!;
  const { left, top, width, height } = plot.getBoundingClientRect();
  for (const [type, x, y] of steps) {
    plot.dispatchEvent(new PointerEvent(type, { bubbles: true, isPrimary: true, pointerId: 7, pointerType: "touch", clientX: left + x * width, clientY: top + y * height }));
  }
};

const AT_REST = { pill: "", told: "Today, 1.0000 PAB", at: 100, grey: false };

inBrowser("a finger that goes along the graph shows each day's value above it, and today's when it's lifted", async (open) => {
  const page = await atTheReadBack(open);
  assert.deepEqual(await page.evaluate(shown), AT_REST);
  await page.evaluate(finger, [["pointerdown", 0.6, 0.9], ["pointermove", 0.5, 0.9], ["pointermove", 0.41, 1.3]]);
  await settles(page, () => (document.querySelector(".rate-pill") ? "" : "nothing above the graph"));
  assert.deepEqual(await page.evaluate(shown), { pill: "0.9979 PAB Fri 13 Nov", told: "Fri 13 Nov, 0.9979 PAB", at: 41, grey: true });
  await page.evaluate(finger, [["pointermove", -0.2, 0.5]]);
  await settles(page, () => (/ 1 Nov/.test(document.querySelector(".rate-pill")!.textContent!) ? "" : "past the edge it isn't at the first day"));
  await page.evaluate(finger, [["pointerup", 0.4, 0.5]]);
  await settles(page, () => (document.querySelector(".rate-pill") ? "the value is still there" : ""));
  assert.deepEqual(await page.evaluate(shown), AT_REST);
});

inBrowser("a finger that rests on the graph shows the day under it, and one that goes up or down leaves it to the page", async (open) => {
  const page = await atTheReadBack(open);
  assert.equal(await page.evaluate(() => getComputedStyle(document.querySelector(".rate-plot")!).touchAction), "pan-y");
  await page.evaluate(finger, [["pointerdown", 0.2, 0.5], ["pointermove", 0.21, 0.9], ["pointercancel", 0.21, 0.9]]); // The browser scrolls from here on.
  await pause(200);
  assert.deepEqual(await page.evaluate(shown), AT_REST);
  // Whether the page may still scroll by it.
  const scrolls = () => document.querySelector(".rate-plot")!.dispatchEvent(new Event("touchmove", { bubbles: true, cancelable: true }));
  await page.evaluate(finger, [["pointerdown", 0.2, 0.5]]);
  await settles(page, () => (document.querySelector(".rate-pill") ? "" : "a finger that rests there shows nothing"));
  await page.evaluate(finger, [["pointermove", 0.21, 0.9]]);
  assert.equal(await page.evaluate(scrolls), true, "it rested first, and is still free to scroll");
  await page.evaluate(finger, [["pointermove", 0.7, 0.9]]);
  assert.equal(await page.evaluate(scrolls), false, "it went along the graph");
  await page.evaluate(finger, [["pointerup", 0.7, 0.9]]);
  await settles(page, () => (document.querySelector(".rate-pill") ? "the value is still there" : ""));
});

inBrowser("the mouse needn't press, and the arrow keys go from day to day", async (open) => {
  const page = await atTheReadBack(open, { size: "wide screen" });
  const at = await page.evaluate(() => {
    const { left, top, width, height } = document.querySelector(".rate-plot")!.getBoundingClientRect();
    return { x: left + width / 2, y: top + height / 2, under: top + height + 200 };
  });
  await page.mouse.move(at.x, at.y);
  await settles(page, () => (document.querySelector(".rate-pill") ? "" : "the mouse shows nothing"));
  await page.mouse.move(at.x, at.under);
  await settles(page, () => (document.querySelector(".rate-pill") ? "the value is still there" : ""));

  await page.evaluate(() => document.querySelector<HTMLElement>(".rate-plot input")!.focus());
  const told = async (key: string) => {
    await page.keyboard.press(key);
    await pause(60);
    return (await page.evaluate(shown)).told;
  };
  assert.match((await told("ArrowLeft"))!, /^Sun 29 Nov, /);
  assert.match((await told("ArrowLeft"))!, /^Sat 28 Nov, /);
  assert.match((await told("ArrowRight"))!, /^Sun 29 Nov, /);
  assert.match((await told("Home"))!, /^Sun 1 Nov, /);
  assert.equal(await told("End"), "Today, 1.0000 PAB");
  await told("ArrowLeft");
  await page.evaluate(() => (document.activeElement as HTMLElement).blur());
  await settles(page, () => (document.querySelector(".rate-pill") ? "the value is still there" : ""));
  const names = await page.evaluate(() => ["[role=img]", "input"].map((what) => document.querySelector(`.rate-plot ${what}`)!.getAttribute("aria-label")));
  assert.deepEqual(names, ["From 1.0000 PAB on 1 Nov to 1.0000 PAB today. Lowest 0.9960 PAB, highest 1.0040 PAB.", "Rate by day"]);
});

inBrowser("a stablecoin that hardly moves looks as if it hardly moves, and its source is named once", async (open) => {
  const page = await atTheReadBack(open, { api: { "/api/rates/USDT": COIN } });
  await says(page, [{ type: "tool", name: "get_quote", reason: "", result: COIN_QUOTE }]);
  await settles(page, () => (/USDT/.test(document.querySelector(".quote")?.textContent ?? "") && document.querySelector(".rate-dot") ? "" : "no graph of the coin"));
  const { tall, ticks, words, link } = await page.evaluate(() => {
    const plot = document.querySelector(".rate-plot")!.getBoundingClientRect();
    return {
      tall: (document.querySelector<SVGPathElement>(".rate-line path")!.getBBox().height / 100) * plot.height,
      ticks: [...document.querySelectorAll(".rate-axis li")].map((tick) => tick.textContent),
      words: (document.querySelector(".quote") as HTMLElement).innerText,
      link: document.querySelector<HTMLAnchorElement>(".quote a")!.href,
    };
  });
  assert.ok(tall < 12, `its month is ${tall} pixels tall`);
  assert.deepEqual(ticks, ["1.05", "1.00", "0.95"]);
  assert.equal(words.match(/Powered by CoinPaprika/g)?.length, 1);
  assert.equal(words.match(/simulated/gi)?.length, 1);
  assert.equal(link, "https://coinpaprika.com/");
});

/** How far under the top of the card its parts stand, and his words under it. */
const heights = () => {
  const top = (what: string) => document.querySelector(what)!.getBoundingClientRect().top;
  return [".quote-rate", ".quote-note", ".quote-stack", ".quote-facts", ".captions"].map((what) => Math.round(top(what) - top(".quote")));
};

inBrowser("rates that come late, or not at all, move nothing on the card", async (open) => {
  let come = () => {};
  const page = await atTheReadBack(open, { hold: /^\/api\/rates/, until: new Promise<void>((done) => (come = done)) }, () => (document.querySelector(".quote-chart") ? "" : "no place for the graph"));
  const [before, window] = [await page.evaluate(heights), await page.evaluate(() => scrollY)];
  assert.equal(await page.evaluate(() => document.querySelector(".quote-rate")!.textContent), "1 USD = 0.9974 PABLocked");
  come();
  await settles(page, graphThere);
  await standsStill(page);
  assert.deepEqual([await page.evaluate(heights), await page.evaluate(() => scrollY)], [before, window]);

  const without = await atTheReadBack(open, { api: { "/api/rates/PAB": null } }, () => (document.querySelector(".rate-none") ? "" : "nothing says that the graph didn't come"));
  assert.deepEqual(await without.evaluate(heights), before);
});

inBrowser("the year is asked for only when somebody wants it, and made-up history offers no choice", async (open) => {
  const page = await atTheReadBack(open, { api: { "/api/rates/PAB": { ...RATES, history_days: 364 }, "/api/rates/PAB?days=365": YEAR } });
  const asked = () => performance.getEntriesByType("resource").filter(({ name }) => name.includes("days=365")).length;
  const press = (name: string) => [...document.querySelectorAll<HTMLElement>(".rate-ranges button")].find((button) => button.textContent === name)!.click();
  const from = () => document.querySelector(".rate-dates span")?.textContent;
  assert.deepEqual([await page.evaluate(asked), await page.evaluate(from)], [0, "1 Nov"]);
  await page.evaluate(press, "1 year");
  await settles(page, () => (document.querySelector(".rate-dates span")?.textContent === "1 Dec 2025" ? "" : "no year"));
  await page.evaluate(press, "1 week");
  await settles(page, () => (document.querySelector(".rate-dates span")?.textContent === "23 Nov" ? "" : "no week"));
  await page.evaluate(press, "1 year");
  await settles(page, () => (document.querySelector(".rate-dates span")?.textContent === "1 Dec 2025" ? "" : "no year the second time"));
  assert.equal(await page.evaluate(asked), 1);

  const made = { ...RATES, series_source: "simulated", series_provider: "simulator", history_days: 0 };
  const simulated = await atTheReadBack(open, { api: { "/api/rates/PAB": made } });
  assert.equal(await simulated.evaluate(() => document.querySelectorAll(".rate-ranges button").length), 0);
  assert.match(await simulated.evaluate(() => document.querySelector(".quote-note")!.textContent!), /history and today's moves are simulated/);
});

inBrowser("on a small phone his last sentence stays in sight while the card is scrolled, and right above the text box", async (open) => {
  const page = await atTheReadBack(open, { size: "small phone" });
  const words = () => {
    const box = document.querySelector(".captions")!.getBoundingClientRect();
    const input = document.querySelector("#caller-text")!.getBoundingClientRect();
    if (box.top < 0 || input.bottom > innerHeight) return `his words are at ${box.top} to ${box.bottom} of ${innerHeight}`;
    return input.bottom - box.top <= 200 ? "" : `with the keyboard open, his words are ${input.bottom - box.top} above it`; // What a small phone has left.
  };
  await settles(page, words);
  await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
  await pause(200);
  assert.equal(await page.evaluate(() => scrollY), 0);
  await settles(page, words);
});

inBrowser("one sees that the rate is locked, and that it no longer is", async (open) => {
  const page = await atTheReadBack(open);
  assert.equal(await page.evaluate(() => document.querySelector(".quote-lock")?.textContent), "Locked");
  await says(page, part(3));
  await settles(page, () => (document.querySelector(".quote-sent") ? "" : "it wasn't sent"));
  assert.equal(await page.evaluate(() => document.querySelector(".quote-lock")), null);
});

inBrowser("a tap on the amount asks him for another one, and the card shows only what the server quotes", async (open) => {
  const page = await atTheReadBack(open);
  const amount = () => document.querySelector(".quote-box-amount .sr-only")?.textContent;
  await page.click(".quote-change");
  const box = await page.evaluate(() => {
    const input = document.activeElement as HTMLInputElement;
    return { id: input.id, line: input.value, figure: input.value.slice(input.selectionStart!, input.selectionEnd!), keys: input.inputMode };
  });
  assert.deepEqual(box, { id: "caller-text", line: "Make it 2,500 dollars.", figure: "2,500", keys: "decimal" });
  for (const key of "300") await page.keyboard.press(key);
  assert.equal(await page.evaluate(amount), "2,500.00", "nothing is quoted yet");
  await page.keyboard.press("Enter");
  await settles(page, () => {
    const { type, text } = (window as any).desk.sent.at(-1);
    return type === "text" && text === "Make it 300 dollars." ? "" : `he was told "${text}"`;
  });
  assert.equal(await page.evaluate(amount), "2,500.00", "still the server's");

  const quote = part(2).find((message) => message.name === "get_quote")!;
  await says(page, [{ ...quote, result: { ...(quote.result as object), amount_usd: 300, fee_usd: 2.8, receive_amount: 299.22 } }]);
  await settles(page, () => (document.querySelector(".quote-box-amount .sr-only")?.textContent === "300.00" ? "" : "the new quote isn't on the card"));

  await says(page, part(3));
  await settles(page, () => (document.querySelector(".quote-change") ? "the amount can still be changed after it was sent" : ""));
  await says(page, [{ type: "tool", name: "get_quote", reason: "", result: COIN_QUOTE }]);
  await settles(page, () => (/USDT/.test(document.querySelector(".quote")?.textContent ?? "") ? "" : "no quote for the coin"));
  assert.equal(await page.evaluate(() => document.querySelector(".quote-change")), null, "he isn't asked for coins in dollars");
});
