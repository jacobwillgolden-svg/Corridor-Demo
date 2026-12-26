import assert from "node:assert/strict";
import { asked, inBrowser, part, pause, says, settles, startCall, type Page } from "./page.ts";

const SWAP = {
  type: "tool", name: "get_quote", reason: "A swap.",
  result: {
    allowed: true, kind: "swap_coin", amount_usd: 500, send_currency: "USD", fee_usd: 2.5, rate: 3550, eta_minutes: 1, receive_amount: 500,
    receive_currency: "ETH", from_coin: "USDC", from_amount: 500, coin: "ETH", coin_amount: 0.14, desk_rate: 3560, rate_source: "live",
    rate_as_of: "2026-12-25", routes: 1,
  },
};

const fetched = (page: Page) =>
  page.evaluate(() =>
    performance.getEntriesByType("resource").map((entry) => entry.name.split("/").pop() ?? "").filter((name) => /^(usd|usdt|usdc|btc|eth)-.*(webp|glb)$/.test(name)));

const drawn = (page: Page, where: string, count: number) =>
  settles(page, ({ where, count }) => {
    const pictures = [...document.querySelectorAll<HTMLImageElement>(`${where} img`)].filter((img) => img.complete && img.naturalWidth);
    return pictures.length === count ? "" : `${where} shows ${pictures.length} coins, not ${count}`;
  }, { where, count });

inBrowser("the coins come with the call, and the price card keeps its pictures without 3D", async (open) => {
  const page = await open();
  await settles(page, () => (document.querySelector(".start-row .primary") ? "" : "there is no button to start a call"));
  assert.deepEqual(await fetched(page), [], "a coin was fetched before a call");
  await startCall(page);
  await says(page, [...part(0), ...part(1)]);
  await drawn(page, ".wallet", 5);
  await says(page, [SWAP]);
  await drawn(page, ".quote", 2);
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
