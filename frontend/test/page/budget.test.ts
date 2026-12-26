// From frontend/: npm run test:page
import assert from "node:assert/strict";
import { readFile, stat } from "node:fs/promises";
import { join } from "node:path";
import { test } from "node:test";
import { asked, built, inBrowser, part, pause, says, settles, startCall } from "./page.ts";

/** What a visitor on a weak connection waits for, in bytes on the wire. A phone gets about 14,000 with the first answer, before it has to
 *  confirm anything. At 1.5 Mbit/s and 300 ms there and back, 100,000 more take about two seconds. */
const MOST = {
  "the page itself, with its words and a button that answers": 9_000,
  // It was 9,000 before he could tell the caller from his own voice and from a loud room, and before a tapped yes waited for a "No, wait".
  // That code has to be there when the microphone opens, and takes 20 ms at 1.5 Mbit/s. The networks behind it come later, and only where the
  // line has room for them.
  "what a call needs besides": 12_900,
  "the rest of the first screen": 90_000,
  "the page below the call": 25_000,
};

const SCENES = /three|\.glb|block-|cells-|lines-|states-|hero-[\w-]+\.js|scene-|Globe|countries/;
const EXTRAS = /\.(avif|webp|woff2|glb)$/;

test("the page stays light", async () => {
  const folder = await built();
  const page = await readFile(join(folder, "index.html"), "utf8");
  const files = JSON.parse(/\{"call":\[.*?\]\}/.exec(page)![0]) as { call: string[]; page: string[]; rules: string[] };
  const size = async (names: string[]) => (await Promise.all(names.map(async (name) => (await stat(join(folder, `${name}.br`)).catch(() => stat(join(folder, name)))).size))).reduce((a, b) => a + b, 0);
  const rest = (await readFile(join(folder, files.page.at(-1)!), "utf8")).match(/assets\/(Rest|ErrorBoundary|destinations|sharpen)-[\w-]+\.(js|css)/g) ?? [];
  const weighs = {
    "the page itself, with its words and a button that answers": await size(["index.html"]),
    "what a call needs besides": await size(files.call),
    "the rest of the first screen": await size([...files.page, ...files.rules]),
    "the page below the call": await size([...new Set(rest)].filter((name) => !files.page.includes(`/${name}`))),
  };
  console.log(weighs);
  for (const [what, most] of Object.entries(MOST)) {
    const now = weighs[what as keyof typeof weighs];
    assert.ok(now > 100 && now <= most, `${what}: ${now} bytes, and ${most} is the most`);
  }
});

inBrowser("the button answers with nothing but the page itself", async (open) => {
  let arrives = () => {};
  const page = await open({ hold: /assets\//, until: new Promise((done) => (arrives = done)) });
  try {
    await settles(page, () => (document.querySelector(".start-row .primary") ? "" : "there is no button to start a call"));
    await page.click(".start-row .primary");
    await settles(page, () => (/Calling the desk/.test(document.querySelector("#calling:not([hidden])")?.textContent ?? "") ? "" : "a tap does nothing"));
  } finally {
    arrives();
  }
});

inBrowser("a tap counts as soon as the button is there, also when the rest of the page is still on its way", async (open) => {
  let arrives = () => {};
  const page = await open({ half: "Start a call</button>", until: new Promise((done) => (arrives = done)) });
  try {
    await settles(page, () => (document.querySelector(".start-row .primary") ? "" : "there is no button to start a call"));
    await page.click(".start-row .primary");
    await settles(page, () => (/Calling the desk/.test(document.querySelector("#calling:not([hidden])")?.textContent ?? "") ? "" : "a tap does nothing"));
  } finally {
    arrives();
  }
  await settles(page, () => (document.querySelector(".call-panel") ? "" : "the call doesn't come up with the page"), undefined, 8); // It leaves the phone to the call until he is heard, or for five seconds.
});

inBrowser("no scene, picture or font is fetched before a call can be made", async (open) => {
  let arrives = () => {};
  const page = await open({ line: { effectiveType: "3g" }, hold: /assets\/.*\.js/, until: new Promise((done) => (arrives = done)) });
  await settles(page, () => (document.querySelector(".start-row .primary") ? "" : "there is no first screen"));
  await pause(500);
  const before = asked.filter((path) => SCENES.test(path) || EXTRAS.test(path));
  arrives();
  assert.deepEqual(before, []);
  await settles(page, () => (document.documentElement.dataset.up === "" ? "" : "the page doesn't come up"));
  assert.ok(!asked.some((path) => path.startsWith("/api/rates") || path === "/api/ticker"), "and the first screen doesn't ask for market rates");
});

const everySection = async (page: Parameters<typeof settles>[0]) => {
  for (const what of [".rule-band", "#regulators", ".foot-scene"]) {
    await page.evaluate((what) => document.querySelector(what)?.scrollIntoView({ behavior: "instant" }), what);
    await pause(400);
  }
};

inBrowser("with the data saver on no scene is ever fetched, and its still picture stands there", async (open) => {
  const page = await open({ line: { saveData: true } });
  await startCall(page);
  await says(page, part(0));
  await settles(page, () => (document.querySelector<HTMLImageElement>(".hero .still.here")?.naturalWidth ? "" : "no picture beside the call"));
  await page.click(".end");
  await page.click(".to-record"); // This fetches the page below, which nothing else has done.
  await settles(page, () => (document.querySelector("#record") ? "" : "the example call doesn't come"));
  await everySection(page);
  for (const what of [".rule-canvas", ".regulators-globe"]) {
    await page.evaluate((what) => document.querySelector(what)!.scrollIntoView({ behavior: "instant" }), what);
    await settles(page, (what) => (document.querySelector<HTMLImageElement>(`${what} .still.here`)?.naturalWidth ? "" : `no picture in ${what}`), what);
  }
  assert.deepEqual(asked.filter((path) => SCENES.test(path)), []);
});

inBrowser("on a weak line the scenes wait until nobody is on the phone", async (open) => {
  const page = await open({ line: { effectiveType: "3g" }, slow: 40 });
  await settles(page, () => (document.fonts.status === "loaded" && document.documentElement.dataset.up === "" ? "" : "the first screen isn't there"), undefined, 15);
  await startCall(page);
  await says(page, part(0));
  await settles(page, () => (document.querySelector(".hero .still.here") ? "" : "no picture beside the call"));
  const before = asked.length;
  await pause(2500);
  assert.deepEqual(asked.filter((path) => SCENES.test(path)), [], "nothing takes the line from the call");
  assert.deepEqual(asked.slice(before).filter((path) => !/^\/api\/|live-mic\.js|\.(avif|webp|woff2)$/.test(path)), [], "whatever it is");
  await page.click(".end");
  const end = Date.now() + 8000;
  while (!asked.some((path) => SCENES.test(path)) && Date.now() < end) await pause(100);
  assert.ok(asked.some((path) => SCENES.test(path)), "the scene comes after the call");
});
