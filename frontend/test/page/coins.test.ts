import assert from "node:assert/strict";
import { asked, inBrowser, part, pause, says, settles, startCall, type Page } from "./page.ts";

const swap = (coin: string) => ({
  type: "tool", name: "get_quote", reason: "A swap.",
  result: {
    allowed: true, kind: "swap_coin", amount_usd: 500, send_currency: "USD", fee_usd: 2.5, rate: 3550, eta_minutes: 1, receive_amount: 500,
    receive_currency: coin, from_coin: "USDC", from_amount: 500, coin, coin_amount: 0.14, desk_rate: 3560, rate_source: "live",
    rate_as_of: "2026-12-25", routes: 1,
  },
});
const SWAP = swap("ETH");

const fetched = (page: Page) =>
  page.evaluate(() =>
    performance.getEntriesByType("resource").map((entry) => entry.name.split("/").pop() ?? "").filter((name) => /^(usd|usdt|usdc|btc|eth)-.*(webp|glb)$/.test(name)));

const drawn = (page: Page, where: string, count: number) =>
  settles(page, ({ where, count }) => {
    const pictures = [...document.querySelectorAll<HTMLImageElement>(`${where} img`)].filter((img) => img.complete && img.naturalWidth);
    return pictures.length === count ? "" : `${where} shows ${pictures.length} coins, not ${count}`;
  }, { where, count });

/** Pictures that show another coin than the letters beside them say. */
const mixedUp = (page: Page) =>
  page.evaluate(() => [...document.querySelectorAll(".wallet .held, .quote-box")].flatMap((one) => {
    const name = one.querySelector(".held-name, .quote-box-code")?.textContent ?? "USD";
    const shows = /\/(\w+)-[^/]*$/.exec(one.querySelector("img")?.src ?? "")?.[1].toUpperCase() ?? "";
    return shows && shows !== name ? [`${shows} beside ${name}`] : [];
  }));

/** The coins that the wallet names in letters. On a phone it does so only where there is no picture. */
const named = () => [...document.querySelectorAll<HTMLElement>(".held-name")].filter((name) => name.getClientRects().length).map((name) => name.textContent).join();

inBrowser("the coins come with the call, and the price card keeps its pictures without 3D", async (open) => {
  const page = await open();
  await settles(page, () => (document.querySelector(".start-row .primary") ? "" : "there is no button to start a call"));
  assert.deepEqual(await fetched(page), [], "a coin was fetched before a call");
  await startCall(page);
  await says(page, [...part(0), ...part(1)]);
  await drawn(page, ".wallet", 5);
  await says(page, [SWAP]);
  await drawn(page, ".quote", 2);
  assert.deepEqual(await mixedUp(page), []);
  await pause(1500); // The model is fetched when the page is idle, and can't be drawn: desk.js takes WebGL away.
  await settles(page, () =>
    [...document.querySelectorAll<HTMLElement>(".coin img")].every((img) => getComputedStyle(img).visibility === "visible") ? "" : "a picture is gone");
});

inBrowser("no model is fetched for someone who saves data or is on a weak line", async (open) => {
  // Safari says nothing of the line, so there the page goes by how its own files came.
  for (const visit of [{ line: { saveData: true } }, { line: { effectiveType: "3g" } }, { slow: 60 }]) {
    const page = await open(visit);
    await settles(page, () => (document.fonts.status === "loaded" && document.documentElement.dataset.up === "" ? "" : "the first screen isn't there"), undefined, 15);
    await startCall(page);
    await says(page, [...part(0), ...part(1), SWAP]);
    await drawn(page, ".quote", 2);
    await pause(1500);
    assert.deepEqual(asked.filter((path) => /\.glb|\/view-|\/three/.test(path)), [], JSON.stringify(visit));
  }
});

inBrowser("a line that has got weak since the page came fetches no model beside his voice", async (open) => {
  let arrives = () => {};
  const page = await open({ hold: /\/eth-(?!small)/, until: new Promise((done) => (arrives = done)) });
  try {
    await startCall(page);
    await says(page, [...part(0), ...part(1), SWAP]);
    await drawn(page, ".quote", 1);
    await pause(700);
  } finally {
    arrives();
  }
  await drawn(page, ".quote", 2);
  await pause(1500);
  assert.deepEqual(asked.filter((path) => path.endsWith(".glb")).map((path) => /(\w+)-[^/]*$/.exec(path)![1]), ["usdc"], "the picture of that one came at once");
});

inBrowser("a coin whose picture gets lost on the way is named, and leaves no broken picture on the price card", async (open) => {
  const page = await open({ line: { effectiveType: "3g" }, lose: /(usdt-small|usdc-(?!small))/, never: true });
  await startCall(page);
  await says(page, [...part(0), ...part(1)]);
  await drawn(page, ".wallet", 4);
  await settles(page, () => ([...document.querySelectorAll<HTMLImageElement>(".wallet img")].every((img) => img.complete) ? "" : "a picture is still on its way"));
  assert.equal(await page.evaluate(named), "USDT");
  await says(page, [SWAP]);
  await drawn(page, ".quote", 1);
  await settles(page, () =>
    [...document.querySelectorAll<HTMLImageElement>(".quote .coin img")].some((img) => img.getClientRects().length && img.complete && !img.naturalWidth) ? "a broken picture stands on the card" : "");
});

inBrowser("until its picture is there a coin is named, and no other coin stands beside an amount", async (open) => {
  let arrives = () => {};
  const page = await open({ line: { effectiveType: "3g" }, hold: /-small-|\/eth-/, until: new Promise((done) => (arrives = done)) });
  try {
    await startCall(page);
    await says(page, [...part(0), ...part(1)]);
    await settles(page, () => (document.querySelectorAll(".wallet .held").length === 5 ? "" : "there is no wallet"));
    assert.equal(await page.evaluate(named), "USDT,USDC,BTC,ETH");
    await says(page, [swap("BTC")]);
    await drawn(page, ".quote", 2);
    await page.evaluate(() => document.querySelectorAll<HTMLElement>(".quote .coin img").forEach((img) => (img.dataset.shows = "bitcoin")));
    await says(page, [SWAP]);
    await settles(page, () => (/ETH/.test(document.querySelector(".quote-box:last-child")!.textContent!) ? "" : "the new price isn't on the card"));
    assert.equal(await page.evaluate(() => document.querySelector(".quote-box:last-child img[data-shows]")), null, "a browser shows the old picture until the new one is there");
  } finally {
    arrives();
  }
  await drawn(page, ".quote", 2);
  await settles(page, () => ([...document.querySelectorAll(".held-name")].some((name) => name.getClientRects().length) ? "the names are still there" : ""));
});

inBrowser("in 3D a coin turns by hand, a tap is one on its box, and a phone that takes the graphics away leaves the picture", async (open) => {
  const page = await open({ draws3D: true, hold: /assets\/(hero|scene)-/, until: new Promise(() => {}) }); // Without the big scenes, which take long here.
  if (!(await page.evaluate(() => /Chrome/.test(navigator.userAgent)))) return; // Without a graphics chip only Chromium draws in 3D.
  await page.evaluate(() => {
    const make = HTMLCanvasElement.prototype.getContext as any, drawing: WebGLRenderingContext[] = ((window as any).drawing = []);
    (HTMLCanvasElement.prototype as any).getContext = function (kind: string, ...rest: unknown[]) {
      const made = make.call(this, kind, ...rest);
      if (made && kind.startsWith("webgl") && !drawing.includes(made)) drawing.push(made);
      return made;
    };
  });
  await startCall(page);
  await says(page, [...part(0), ...part(1), ...part(2)]);
  await settles(page, () => (document.querySelector(".quote .coin canvas") ? "" : "the coin stays a picture"), undefined, 20);
  await settles(page, () => {
    const { top, bottom } = document.querySelector(".quote .coin")!.getBoundingClientRect(), before = (window as any).was;
    (window as any).was = top;
    return top === before && top >= 0 && bottom <= innerHeight ? "" : "the card still moves";
  });
  const seen = () => page.evaluate(() => document.querySelector<HTMLCanvasElement>(".quote .coin canvas")!.toDataURL());
  const asks = () => page.evaluate(() => document.activeElement?.id === "caller-text");
  const { x, y } = await page.evaluate(() => { const { x, y, width, height } = document.querySelector(".quote .coin")!.getBoundingClientRect(); return { x: x + width / 2, y: y + height / 2 }; });
  const still = await seen();
  await page.mouse.move(x, y);
  await page.mouse.down();
  for (let to = 1; to <= 15; to++) await page.mouse.move(x - to, y);
  await page.mouse.up();
  await pause(100);
  assert.notEqual(await seen(), still, "a drag doesn't turn it");
  assert.equal(await asks(), false, "a drag asks for another amount");
  await page.mouse.move(x, y);
  await page.mouse.down();
  for (const to of [1, 2, 3, 2, 1, 2, 3, 2, 1, 2, 3]) await page.mouse.move(x + to, y); // Nobody's finger is quite still.
  await page.mouse.up();
  assert.equal(await asks(), true, "a tap doesn't");
  await page.evaluate(() => (window as any).drawing.forEach((gl: WebGLRenderingContext) => gl.getExtension("WEBGL_lose_context")?.loseContext()));
  await settles(page, () => {
    const coin = document.querySelector(".quote .coin")!;
    return !coin.querySelector("canvas") && getComputedStyle(coin.querySelector("img")!).visibility === "visible" ? "" : "the picture isn't back";
  });
});
