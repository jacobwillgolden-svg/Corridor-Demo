// From frontend/: npm run test:page
import assert from "node:assert/strict";
import { inBrowser, part, pause, RATES, says, settles, startCall, type Page } from "./page.ts";

type Open = Parameters<Parameters<typeof inBrowser>[1]>[0];
type Visit = NonNullable<Parameters<Open>[0]>;

const COIN = { ...RATES, code: "USDT", kind: "coin", source: "simulated", provider: "simulator", series_source: "simulated", series_provider: "simulator", history_days: 0, mid: 0.9998 };
const COIN_QUOTE = {
  allowed: true, kind: "send_coin", coin: "USDT", coin_amount: 100, amount_usd: 99.98, fee_usd: 1, rate: 0.9998, desk_rate: 0.9998, receive_amount: 99.98,
  receive_currency: "USD", eta_minutes: 2, network: "Tron", route: "Tron network", routes: 1, keeps: 99, rate_source: "simulated", rate_as_of: "2026-11-30T11:55:00Z",
};
const YEAR = {
  ...RATES, history_days: 364,
  series: Array.from({ length: 365 }, (_, day) => ({ date: new Date(Date.parse("2025-12-01") + day * 86_400_000).toISOString().slice(0, 10), rate: 0.7 + day / 1000 })),
};
const MADE_UP = { ...RATES, series_source: "simulated", series_provider: "simulator", history_days: 0 };

const QUOTED = part(2).find((message) => message.name === "get_quote")!;

/** The buttons for a week, a month and a year. */
const RANGE = [1, 2, 3].map((n) => `.rate-ranges button:nth-child(${n})`);

const graphThere = () => (document.querySelector(".rate-dot") ? "" : "no graph");

/** Until the card has slid in, its line is drawn, and the window has followed it. */
async function standsStill(page: Page) {
  await page.evaluate(async () => {
    const moves = [...document.querySelector(".call-panel")!.getAnimations(), ...document.querySelector(".quote")!.getAnimations({ subtree: true })];
    await Promise.allSettled(moves.filter(({ effect }) => effect!.getComputedTiming().endTime !== Infinity).map((move) => move.finished));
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

/** What stands above the graph, what a screen reader says, how far along the dot is and how far the line has its colour, both in percent, and whether
 *  the rest of it is grey. */
const shown = () => {
  const [dot, plot] = [".rate-dot", ".rate-plot"].map((what) => document.querySelector(what)!.getBoundingClientRect());
  return {
    pill: document.querySelector(".rate-pill")?.textContent ?? "",
    told: document.querySelector(".rate-plot input")!.getAttribute("aria-valuetext"),
    at: Math.round(((dot.x + dot.width / 2 - plot.x) / plot.width) * 100),
    coloured: Math.round(100 - Number(/([\d.]+)%/.exec(getComputedStyle(document.querySelector(".rate-line")!).clipPath)![1])),
    grey: getComputedStyle(document.querySelector(".rate-after")!).visibility === "visible",
  };
};

/** Fingers, by shares of the graph's width and height. The second one has the number 8. */
const finger = (steps: [type: string, x: number, y: number, id?: number][]) => {
  const plot = document.querySelector(".rate-plot")!;
  const { left, top, width, height } = plot.getBoundingClientRect();
  for (const [type, x, y, pointerId = 7] of steps) {
    plot.dispatchEvent(new PointerEvent(type, { bubbles: true, isPrimary: pointerId === 7, pointerId, pointerType: "touch", clientX: left + x * width, clientY: top + y * height }));
  }
};

const AT_REST = { pill: "", told: "Today, 1.0000 PAB", at: 100, coloured: 100, grey: false };

inBrowser("a finger that goes along the graph shows each day's value above it, and today's when it's lifted", async (open) => {
  const page = await atTheReadBack(open);
  const [plot, card] = await page.evaluate(() => [".rate-plot", ".quote"].map((what) => document.querySelector(what)!.getBoundingClientRect().height));
  assert.ok(plot >= card * 0.24, `a graph of ${plot} pixels in a card of ${card}, and there is a slip on it as well`);
  await page.evaluate(() => void Object.defineProperty(navigator, "vibrate", { value: () => ((window as any).ticks = ((window as any).ticks ?? 0) + 1), configurable: true }));
  assert.deepEqual(await page.evaluate(shown), AT_REST);
  await page.evaluate(finger, [["pointerdown", 0.6, 0.9], ["pointermove", 0.5, 0.9], ["pointermove", 0.41, 1.3], ["pointermove", 0.415, 1.3]]);
  await settles(page, () => (document.querySelector(".rate-pill") ? "" : "nothing above the graph"));
  assert.deepEqual(await page.evaluate(shown), { pill: "0.9979 PAB Fri 13 Nov", told: "Fri 13 Nov, 0.9979 PAB", at: 41, coloured: 41, grey: true });
  assert.equal(await page.evaluate(() => (window as any).ticks), 1, "a light touch for another day, and none for the same");
  const [under, top] = await page.evaluate(() => [document.querySelector(".rate-pill")!.getBoundingClientRect().bottom, document.querySelector(".rate-plot")!.getBoundingClientRect().top]);
  assert.ok(under <= top, "the finger covers the value");
  await page.evaluate(finger, [["pointerdown", 0.8, 0.5, 8], ["pointerup", 0.8, 0.5, 8], ["pointermove", -0.2, 0.5]]);
  await settles(page, () => (/ 1 Nov/.test(document.querySelector(".rate-pill")?.textContent ?? "") ? "" : "a second finger ended it, or past the edge it isn't at the first day"));
  await page.evaluate(finger, [["pointerup", 0.4, 0.5]]);
  await settles(page, () => (document.querySelector(".rate-pill") ? "the value is still there" : ""));
  assert.deepEqual(await page.evaluate(shown), AT_REST);
  await page.evaluate(finger, [["pointerdown", 0.6, 0.5, 8], ["pointermove", 0.41, 0.5, 8]]);
  await settles(page, () => (/13 Nov/.test(document.querySelector(".rate-pill")?.textContent ?? "") ? "" : "nothing happens while another finger rests elsewhere"));
});

inBrowser("a finger that rests on the graph shows the day under it, and one that goes up or down leaves it to the page", async (open) => {
  const page = await atTheReadBack(open);
  assert.equal(await page.evaluate(() => getComputedStyle(document.querySelector(".rate-plot")!).touchAction), "pan-y");
  await page.evaluate(finger, [["pointerdown", 0.2, 0.5], ["pointermove", 0.21, 0.9], ["pointercancel", 0.21, 0.9]]); // The browser scrolls from here on.
  await pause(200);
  assert.deepEqual(await page.evaluate(shown), AT_REST);
  // Whether the page may still scroll by it.
  const scrolls = () => document.querySelector(".rate-plot")!.dispatchEvent(new Event("touchmove", { bubbles: true, cancelable: true }));
  await page.evaluate(finger, [["pointerdown", 0.2, 0.5], ["pointermove", 0.214, 0.52]]);
  assert.equal(await page.evaluate(scrolls), true, "a swipe up can begin a few pixels sideways");
  await page.evaluate(finger, [["pointerup", 0.214, 0.52], ["pointerdown", 0.2, 0.5]]);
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
  const caught = await page.evaluate(() => {
    const { x, y, width, height } = document.querySelector(".rate-pill")!.getBoundingClientRect();
    return document.elementFromPoint(x + width / 2, y + height / 2)!.closest(".rate-pill") !== null;
  });
  assert.equal(caught, false, "the value catches the mouse on its way to the buttons it covers");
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

inBrowser("a stablecoin that hardly moves looks as if it hardly moves, and says that it's made up", async (open) => {
  let come = () => {};
  const page = await atTheReadBack(open, { api: { "/api/rates/USDT": COIN }, hold: /USDT/, until: new Promise<void>((done) => (come = done)) });
  await says(page, [{ type: "tool", name: "get_quote", reason: "", result: COIN_QUOTE }]);
  await settles(page, () => (/USDT/.test(document.querySelector(".quote")?.textContent ?? "") ? "" : "no card for the coin"));
  assert.equal(await page.evaluate(() => document.querySelector(".rate-dot")), null, "the last money's graph stands on it");
  come();
  await settles(page, graphThere);
  const { tall, ticks, words, links } = await page.evaluate(() => {
    const plot = document.querySelector(".rate-plot")!.getBoundingClientRect();
    return {
      tall: (document.querySelector<SVGPathElement>(".rate-line path")!.getBBox().height / 100) * plot.height,
      ticks: [...document.querySelectorAll(".rate-axis li")].map((tick) => tick.textContent),
      words: (document.querySelector(".quote") as HTMLElement).innerText,
      links: document.querySelectorAll(".quote a").length,
    };
  });
  assert.ok(tall < 12, `its month is ${tall} pixels tall`);
  assert.deepEqual(ticks, ["1.05", "1.00", "0.95"]);
  assert.deepEqual(words.match(/simulated \w+/gi), ["Simulated history", "Simulated rate"]);
  assert.equal(links, 0, "a source is named that these numbers don't come from");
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
  assert.equal(await without.evaluate(() => document.querySelectorAll(".rate-rule").length), 0, "a line runs through the words");

  const madeUp = await atTheReadBack(open, { api: { "/api/rates/PAB": MADE_UP } });
  assert.deepEqual(await madeUp.evaluate(heights), before);
  assert.equal(await madeUp.evaluate(() => document.querySelector(".rate-ranges")!.textContent), "Simulated history", "it offers no choice");
});

inBrowser("a yes that is quicker than the rates, and a price that a person has to look at, have their graph as well", async (open) => {
  let come = () => {};
  const quick = await atTheReadBack(open, { hold: /^\/api\/rates/, until: new Promise<void>((done) => (come = done)) }, () => (document.querySelector(".quote") ? "" : "no card"));
  await says(quick, part(3));
  await settles(quick, () => (document.querySelector(".quote-sent") ? "" : "it wasn't sent"));
  come();
  await settles(quick, graphThere);
  await standsStill(quick);
  await quick.evaluate(finger, [["pointerdown", 0.6, 0.9], ["pointermove", 0.4, 0.9]]);
  await settles(quick, () => (document.querySelector(".rate-pill") ? "" : "nothing above the graph"));
  const top = await quick.evaluate(() => document.querySelector(".rate-pill")!.getBoundingClientRect().top);
  assert.ok(top >= 0, `the value is ${-top} pixels above the window`);

  const held = await open();
  await startCall(held);
  await says(held, [...part(0), ...part(1), { type: "tool", name: "hand_off_to_human", reason: "", result: { allowed: true, needs_person: true } }, QUOTED]);
  await settles(held, () => (document.querySelector(".quote-held") ? "" : "it isn't held"));
  await settles(held, graphThere);
  assert.deepEqual(await held.evaluate(() => [...document.querySelectorAll(".quote-facts dt")].map((fact) => fact.textContent)), ["Fee"], "it says when it arrives, and it isn't going yet");
  await says(held, part(2)); // He goes on with it, and our code lets it be read back.
  await settles(held, () => (document.querySelector(".quote-ready") ? "" : "he waits for a yes, and the card for a person"));
});

inBrowser("an update that is missed leaves the graph as it was, and what didn't come is asked for again", async (open) => {
  const page = await open({ api: { "/api/rates/PAB": { ...RATES, history_days: 364 }, "/api/rates/PAB?days=365": YEAR } });
  await settles(page, () => (document.documentElement.dataset.up === "" ? "" : "the page doesn't come up")); // Only the rates are to fail, not the page's own files.
  await page.evaluate((coming) => {
    const [w, wait, ask] = [window as any, window.setTimeout, window.fetch];
    w.setTimeout = (run: () => void, ms = 0) => wait(run, ms >= 1000 && ms <= 20_000 ? ms / 50 : ms); // The times between two updates.
    w.fetch = (...given: Parameters<typeof fetch>) => {
      w.asked = (w.asked ?? 0) + 1;
      if (w.now === "slow") return new Promise((_, fail) => void (w.waiting = [...(w.waiting ?? []), fail]));
      return w.now === "offline" ? Promise.reject(new TypeError("offline")) : w.now === "coming" ? Promise.resolve(Response.json(coming)) : ask(...given);
    };
    w.now = "offline";
  }, { ...MADE_UP, history_coming: true });
  const turns = (now: string) => page.evaluate((now) => void Object.assign(window, { now, asked: 0 }), now);
  const asksOn = () => settles(page, () => ((window as any).asked > 2 ? "" : "it doesn't ask again"));
  await startCall(page);
  await says(page, [...part(0), ...part(1), ...part(2)]);
  await settles(page, () => (document.querySelector(".rate-none") ? "" : "nothing says that the graph didn't come"));
  await turns("coming");
  await asksOn();
  assert.equal(await page.evaluate(() => /Simulated history/.test(document.querySelector(".quote")!.textContent!)), false, "the real one is on its way");
  await turns("");
  await settles(page, () => (document.querySelector(".rate-dot") && !document.querySelector(".rate-none") ? "" : "they aren't asked for again"));
  await turns("offline");
  await asksOn();
  assert.equal(await page.evaluate(() => document.querySelectorAll(".rate-dot").length), 1);

  // Somebody has picked a day of the month when the year fails.
  await turns("slow");
  await page.click(RANGE[2]);
  await page.evaluate(() => document.querySelector<HTMLElement>(".rate-plot input")!.focus());
  await page.keyboard.press("ArrowLeft");
  await settles(page, () => (document.querySelector(".picking") ? "" : "no day is picked"));
  await turns("offline");
  await page.evaluate(() => (window as any).waiting.forEach((fail: (error: Error) => void) => fail(new TypeError("offline"))));
  await settles(page, () => (/^The year didn't load/.test(document.querySelector(".rate-none")?.textContent ?? "") ? "" : "nothing says that the year didn't come"));
  assert.equal(await page.evaluate(() => document.querySelector(".picking")), null, "the buttons are hidden behind a day that is gone");
  await page.click(RANGE[1]); // Real presses: the words mustn't lie over the buttons.
  await settles(page, graphThere);
  await page.click(RANGE[2]);
  await settles(page, () => (document.querySelector(".rate-none") ? "" : "it can't fail twice"));
  await turns("");
  await page.click(RANGE[2]);
  await settles(page, () => (document.querySelector(".rate-dates span")?.textContent === "1 Dec 2025" ? "" : "the year isn't asked for again"));

  // Another money whose rates don't come, and back.
  await turns("offline");
  await says(page, [{ type: "tool", name: "get_quote", reason: "", result: COIN_QUOTE }]);
  await settles(page, () => (document.querySelector(".rate-none") ? "" : "nothing says that the coin's graph didn't come"));
  await says(page, [QUOTED]);
  await settles(page, () => (/PAB/.test(document.querySelector(".quote-rate")!.textContent!) && document.querySelector(".rate-none") ? "" : "an empty place without a word"));
  await turns("");
  await settles(page, graphThere);
});

inBrowser("the year is asked for only when somebody wants it, and only once", async (open) => {
  const page = await atTheReadBack(open, { api: { "/api/rates/PAB": { ...RATES, history_days: 364 }, "/api/rates/PAB?days=365": YEAR } });
  const asked = () => performance.getEntriesByType("resource").filter(({ name }) => name.includes("days=365")).length;
  const from = () => document.querySelector(".rate-dates span")?.textContent;
  assert.deepEqual([await page.evaluate(asked), await page.evaluate(from)], [0, "1 Nov"]);
  await page.click(RANGE[2]);
  await settles(page, () => (document.querySelector(".rate-dates span")?.textContent === "1 Dec 2025" ? "" : "no year"));
  // It climbs, and the dot goes with it.
  await page.evaluate(finger, [["pointerdown", 0.6, 0.5], ["pointermove", 0.25, 0.5]]);
  await settles(page, () => (document.querySelector(".rate-pill") ? "" : "nothing above the graph"));
  const off = await page.evaluate(() => {
    const [dot, plot] = [".rate-dot", ".rate-plot"].map((what) => document.querySelector(what)!.getBoundingClientRect());
    const [x, y] = [((dot.x + 5 - plot.x) / plot.width) * 100, ((dot.y + 5 - plot.y) / plot.height) * 100];
    const points = document.querySelector(".rate-line path")!.getAttribute("d")!.slice(1).split("L").map((point) => point.split(" ").map(Number));
    return { from: Math.abs(points.sort((a, b) => Math.abs(a[0] - x) - Math.abs(b[0] - x))[0][1] - y), middle: Math.abs(50 - y) };
  });
  assert.ok(off.from < 1 && off.middle > 10, `the dot is ${off.from} percent off the line`);
  await page.evaluate(finger, [["pointerup", 0.25, 0.5]]);
  await page.click(RANGE[0]);
  await settles(page, () => (document.querySelector(".rate-dates span")?.textContent === "23 Nov" ? "" : "no week"));
  await page.click(RANGE[2]);
  await settles(page, () => (document.querySelector(".rate-dates span")?.textContent === "1 Dec 2025" ? "" : "no year the second time"));
  assert.equal(await page.evaluate(asked), 1);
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
  // A keyboard that shortens the window takes room from his words.
  await page.evaluate(() => void Object.assign(document.querySelector<HTMLElement>(".captions")!.style, { minHeight: 0, height: "30px" }));
  await settles(page, () => {
    const { scrollHeight, scrollTop, clientHeight } = document.querySelector(".captions")!;
    return clientHeight <= 30 && scrollHeight - scrollTop - clientHeight < 1 ? "" : "the end of his sentence is out of sight";
  });
  await page.evaluate(() => document.querySelector(".captions")!.scrollTo({ top: 0, behavior: "instant" }));
  await pause(100);
  await page.evaluate(() => void (document.querySelector<HTMLElement>(".captions")!.style.height = "40px"));
  await pause(200);
  assert.equal(await page.evaluate(() => document.querySelector(".captions")!.scrollTop), 0, "somebody was reading its start");
});

/** Texts of the card that lie over each other, over the lock, the arrow or a coin, or outside the card, and how much of the card is out of sight. */
const collisions = () => {
  const card = document.querySelector(".quote")!;
  const edge = card.getBoundingClientRect();
  const parts: { name: string; of: Element; left: number; right: number; top: number; bottom: number }[] = [];
  const texts = document.createTreeWalker(card, NodeFilter.SHOW_TEXT);
  while (texts.nextNode()) {
    const { textContent, parentElement: of } = texts.currentNode;
    if (!textContent!.trim() || of!.closest(".sr-only") || parseFloat(getComputedStyle(of!).fontSize) < 1) continue;
    const range = document.createRange();
    range.selectNodeContents(texts.currentNode);
    for (const { left, right, top, bottom, height } of range.getClientRects()) parts.push({ name: textContent!, of: of!, left, right, top: top + height / 5, bottom: bottom - height / 5 });
  }
  for (const [selector, name] of [[".quote-lock", "the lock"], [".quote-swap-icon", "the arrow"], [".coin", "a coin"]]) {
    for (const of of card.querySelectorAll(selector)) if (of.getClientRects().length) parts.push({ name, of, ...of.getBoundingClientRect().toJSON() });
  }
  const found = parts.filter(({ left, right }) => left < edge.left || right > edge.right).map(({ name }) => `${name} sticks out of the card`);
  parts.forEach((a, i) => parts.slice(i + 1).forEach((b) => {
    if (a.of.contains(b.of) || b.of.contains(a.of)) return;
    if (Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1) found.push(`${a.name} lies over ${b.name}`);
  }));
  return { found, above: Math.max(0, Math.round(-edge.top)), under: Math.max(0, Math.round(edge.bottom - document.querySelector(".call-dock")!.getBoundingClientRect().top)) };
};

inBrowser("the longest figures collide with nothing, and the whole card is on the screen", async (open) => {
  const dong = { ...RATES, code: "VND", history_days: 364, mid: 26012.4, desk_buy: 25900, desk_sell: 26100, series: RATES.series.map(({ date, rate }) => ({ date, rate: rate * 26012.4 })) };
  const quote = { ...(QUOTED.result as object), amount_usd: 2500, receive_currency: "VND", rate: 26012.4, receive_amount: 65031000, destination_name: "Vietnam" };
  for (const size of ["phone", "small phone", "laptop", "phone on its side"] as const) {
    const page = await open({ size, api: { "/api/rates/VND": dong } });
    await startCall(page);
    await says(page, [...part(0), ...part(1), { ...QUOTED, result: quote }, { type: "tool", name: "prepare_transfer", reason: "", result: { allowed: true, to: "Nguyen Thi Minh Khai" } }, { type: "stage", stage: "readback" }]);
    await settles(page, graphThere);
    await standsStill(page);
    const lines = await page.evaluate(() => document.querySelector(".captions")!.clientHeight / parseFloat(getComputedStyle(document.querySelector(".caption-text")!).lineHeight));
    assert.ok(Math.abs(lines - Math.round(lines)) < 0.07, `${size}: his words have room for ${lines} lines`);
    const { found, above, under } = await page.evaluate(collisions);
    assert.deepEqual([found, under], [[], 0], size);
    const lineUp = await page.evaluate(() => [...document.querySelectorAll<HTMLElement>(".quote-box-label")].map((line) => line.clientHeight / parseFloat(getComputedStyle(line).fontSize)));
    assert.ok(lineUp.every((height) => height < 2), `${size}: a line above an amount takes two lines: ${lineUp}`);
    const coins = await page.evaluate(() => [...document.querySelectorAll(".quote .coin")].filter((coin) => coin.getClientRects().length).length);
    assert.equal(coins, size === "phone on its side" ? 0 : 1, `${size}: coins on the card`); // On its side there is no room.
    assert.ok(above <= (size === "phone on its side" ? 12 : 0), `${size}: ${above} pixels of the card are above the window`);
  }
});

inBrowser("one sees that the rate is locked, and that it no longer is", async (open) => {
  const lock = () => document.querySelector(".quote-lock")?.textContent;
  const stranger = await open();
  await startCall(stranger);
  await says(stranger, [...part(0), QUOTED]);
  await settles(stranger, graphThere);
  assert.equal(await stranger.evaluate(lock), undefined, "after the ID, that price is looked up again");
  const page = await atTheReadBack(open);
  assert.equal(await page.evaluate(lock), "Locked");
  await says(page, [{ ...QUOTED, result: { ...(QUOTED.result as object), expires_at: Date.now() / 1000 - 1 } }]);
  await settles(page, () => (/run out/.test(document.querySelector(".quote-word")?.textContent ?? "") ? "" : "nothing says that the price has run out"));
  assert.equal(await page.evaluate(lock), undefined);
  await says(page, part(2));
  await settles(page, () => (document.querySelector(".quote-lock") ? "" : "the new price isn't locked"));
  await says(page, part(3));
  await settles(page, () => (document.querySelector(".quote-sent") ? "" : "it wasn't sent"));
  assert.equal(await page.evaluate(() => document.querySelector(".quote-lock")), null);
});

inBrowser("the ID he points to is on the screen, also beside a price", async (open) => {
  for (const size of ["small phone", "phone", "laptop"] as const) {
    const page = await open({ size });
    await startCall(page);
    await says(page, [...part(0), QUOTED]);
    await settles(page, graphThere);
    await standsStill(page);
    const top = await page.evaluate(() => Math.min(...[...document.querySelectorAll(".caller-card dd")].map((figure) => figure.getBoundingClientRect().top)));
    assert.ok(top >= 0, `${size}: "Both are on your screen," and they are ${-top} pixels above it`);
  }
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
  for (const key of "1250,50") await page.keyboard.press(key); // The key for the cents, on many a phone.
  assert.equal(await page.evaluate(amount), "2,500.00", "nothing is quoted yet");
  await page.click(".text-form button"); // Not Enter: number keys have none.
  await settles(page, () => {
    const { type, text } = (window as any).desk.sent.at(-1);
    return type === "text" && text === "Make it 1250.50 dollars." ? "" : `he was told "${text}"`;
  });
  assert.equal(await page.evaluate(amount), "2,500.00", "still the server's");
  await page.evaluate(() => (document.activeElement as HTMLElement).blur());
  await page.click(".quote-box .coin"); // The coin lies on the box, to be turned by hand.
  assert.equal(await page.evaluate(() => (document.activeElement as HTMLInputElement).value), "Make it 2,500 dollars.", "a tap on the coin is one on the box");
  await page.evaluate(() => (document.activeElement as HTMLElement).blur());
  assert.equal(await page.evaluate(() => document.querySelector<HTMLInputElement>("#caller-text")!.inputMode), "text", "letters again for the next line");

  await says(page, [{ ...QUOTED, result: { ...(QUOTED.result as object), amount_usd: 300, fee_usd: 2.8, receive_amount: 299.22 } }]);
  await settles(page, () => (document.querySelector(".quote-box-amount .sr-only")?.textContent === "300.00" ? "" : "the new quote isn't on the card"));

  await says(page, part(3));
  await settles(page, () => (document.querySelector(".quote-change") ? "the amount can still be changed after it was sent" : ""));
  await says(page, [{ type: "tool", name: "get_quote", reason: "", result: COIN_QUOTE }]);
  await settles(page, () => (/USDT/.test(document.querySelector(".quote")?.textContent ?? "") ? "" : "no quote for the coin"));
  assert.equal(await page.evaluate(() => document.querySelector(".quote-change")), null, "he isn't asked for coins in dollars");
});

/** The server's own answers, and what the card makes of them: above the amounts, on the first box, on the second, and under them. */
const CARDS: [what: string, quote: object, ready: object | null, words: string[]][] = [
  ["dollars abroad", QUOTED.result as object, { to: "Maria Gonzalez" }, ["1 USD = 0.9974 PAB", "You send 2,520.40 with the fee 2,500.00 USD", "MG Maria gets in Panama 2,493.50 PAB", "Fee 20.40 USD Arrives in about 12 min"]],
  ["from the bank", { ...(QUOTED.result as object), destination_name: "Philippines", receive_currency: "PHP", rate: 58, receive_amount: 145000, pay_from: "bank", eta_minutes: 4320 }, { to: "Ana Cruz" }, ["1 USD = 58.0000 PHP", "You send 2,520.40 with the fee 2,500.00 USD", "AC Ana gets in the Philippines 145,000 PHP", "Fee 20.40 USD Arrives in about 3 business days"]],
  ["a coin", { ...COIN_QUOTE, routes: 2 }, { to: "Maria Gonzalez", kind: "send_coin", address_end: "Rk8v", network: "Tron", routes: 1 }, ["1 USDT = $0.9998", "You send 100 USDT", "MG Maria gets 100 USDT", "Worth $99.98, saved wallet ending Rk8v", "Fee 1.00 USD extra Arrives in about 2 min"]],
  ["buying", { kind: "buy_coin", coin: "BTC", coin_amount: 0.002164, amount_usd: 200, fee_usd: 1, rate: 92416.27, desk_rate: 92878.35 }, null, ["1 BTC = $92,416.27", "You pay 201.00 with the fee 200.00 USD", "You get 0.002164 BTC", "Fee 1.00 USD Arrives right away"]],
  ["selling", { kind: "sell_coin", coin: "BTC", coin_amount: 0.01, amount_usd: 924.16, fee_usd: 4.62, rate: 92416.27, desk_rate: 91954.19 }, null, ["1 BTC = $92,416.27", "You sell worth $924.16 0.01 BTC", "You get after the fee 919.54 USD", "Fee 4.62 USD Arrives right away"]],
  ["one coin for another", { kind: "swap_coin", coin: "BTC", coin_amount: 0.016921, from_coin: "ETH", from_amount: 0.5, amount_usd: 1563.74, fee_usd: 7.82, rate: 92416.27, desk_rate: 92878.35 }, null, ["1 BTC = $92,416.27", "You swap worth $1,563.74 0.5 ETH", "You get 0.016921 BTC", "Fee 7.82 USD extra Arrives right away"]],
];

inBrowser("the card says what the server quoted, for each way to move money", async (open) => {
  const page = await open();
  await startCall(page);
  await says(page, part(0));
  for (const [what, quote, ready, words] of CARDS) {
    const result = { allowed: true, send_currency: "USD", receive_currency: "USD", receive_amount: 0, eta_minutes: 0, routes: 3, keeps: 99, rate_source: "live", rate_as_of: "2026-11-30T11:55:00Z", ...quote };
    await says(page, [{ type: "tool", name: "get_quote", reason: "", result }, ...(ready ? [{ type: "tool", name: "prepare_transfer", reason: "", result: { allowed: true, ...ready } }] : [])]);
    await settles(page, (words) => {
      const said = [".quote-rate-line", ".quote-box:first-child", ".quote-box:last-child", ".quote-gets", ".quote-facts"].flatMap((part) => {
        const copy = document.querySelector(part)?.cloneNode(true) as HTMLElement | undefined;
        for (const counting of copy?.querySelectorAll("[aria-hidden]:not(.quote-who)") ?? []) counting.remove(); // A figure that still counts up. The final one stands beside it.
        const texts = copy ? document.createTreeWalker(copy, NodeFilter.SHOW_TEXT) : null;
        const found: string[] = [];
        while (texts?.nextNode()) found.push(texts.currentNode.textContent!.trim());
        return copy ? [found.filter(Boolean).join(" ").replace(/ (?=,)/g, "")] : [];
      });
      return JSON.stringify(said) === JSON.stringify(words) ? "" : `the card says ${JSON.stringify(said)}`;
    }, words, 6).catch((error) => assert.fail(`${what}: ${error.message}`));
  }
});
