/** Builds the page and opens it in a real browser, with desk.js standing in for the server and the microphone. */
import assert from "node:assert/strict";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { createServer, type Server, type ServerResponse } from "node:http";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { extname, join, resolve } from "node:path";
import { after, test } from "node:test";
import { build } from "vite";

const HERE = import.meta.dirname;
const TYPES: Record<string, string> = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".woff2": "font/woff2" };

/** What a visitor sees of the page: the window without the browser's own bars. */
export const SIZES = {
  phone: { width: 390, height: 664 },
  "small phone": { width: 320, height: 568 },
  "phone on its side": { width: 750, height: 342 },
  laptop: { width: 1366, height: 650 },
  "wide screen": { width: 1920, height: 960 },
  "very wide screen": { width: 2560, height: 1300 },
} as const;
export type Size = keyof typeof SIZES;

/** The folder with the built page. */
export async function built() {
  await (running ??= start());
  return folder;
}

/** The part of Playwright's page that the tests use. */
export type Page = {
  goto(url: string, options?: object): Promise<unknown>;
  addInitScript<A>(run: (given: A) => void, given: A): Promise<unknown>;
  evaluate<R, A>(run: (given: A) => R, given?: A): Promise<Awaited<R>>;
  click(what: string): Promise<void>;
  fill(what: string, text: string): Promise<void>;
  keyboard: { press(key: string): Promise<void> };
  mouse: { move(x: number, y: number): Promise<void>; down(): Promise<void>; up(): Promise<void> };
};
type Browser = { newPage(options: object): Promise<Page & { close(): Promise<void> }>; close(): Promise<void> };

const DAY = "2026-11-30";
export const RATES = {
  code: "PAB", kind: "currency", mid: 1, desk_buy: 0.992, desk_sell: 1.008, source: "live", provider: "frankfurter", as_of: DAY, stale: false,
  timestamp: `${DAY}T12:00:00Z`, series_source: "live", series_provider: "frankfurter", series_as_of: DAY, history_days: 29,
  series: Array.from({ length: 30 }, (_, day) => ({ date: `2026-11-${String(day + 1).padStart(2, "0")}`, rate: 1 + 0.004 * Math.sin(day) })),
};

let server: Server;
let address = "";
let folder = "";
/** The paths the page has asked for since it was opened, in order. */
export const asked: string[] = [];
const answers = new Map<string, unknown>();
const waiting = new Map<RegExp, Promise<void>>();
const browsers = new Map<string, Browser>();
let running: Promise<void> | undefined;
let pauseAfter = "";
let losing: RegExp | undefined;
let forGood = false;
let pace = 0;
let freeAt = 0;
const NOTHING = /^$/; // No path. What waits for this is the second half of the page.

async function start() {
  folder = await mkdtemp(join(tmpdir(), "corridor-page-"));
  await build({ root: resolve(HERE, "../.."), logLevel: "error", build: { outDir: folder, chunkSizeWarningLimit: 1000 } });
  server = createServer(async (request, response) => {
    const path = new URL(request.url ?? "/", "http://page").pathname;
    asked.push(path);
    const times = (what: string) => asked.filter((one) => one === what).length;
    if (losing?.test(path) && (forGood ? times("/") < 2 : times(path) < 2)) return request.socket.destroy();
    for (const [held, until] of waiting) if (held.test(path)) await until;
    if (path.startsWith("/api/")) {
      const answer = answers.get(request.url ?? "") ?? answers.get(path); // With what is asked for, or for all that is.
      response.writeHead(answer ? 200 : 404, { "Content-Type": "application/json" });
      return response.end(JSON.stringify(answer ?? {}));
    }
    const file = path === "/desk.js" ? join(HERE, "desk.js") : join(folder, path === "/" ? "index.html" : path);
    try {
      const found = await readFile(file);
      const small = pace && path !== "/" ? await readFile(`${file}.gz`).catch(() => null) : null;
      response.writeHead(200, { "Content-Type": TYPES[extname(file)] ?? "application/octet-stream", ...(small ? { "Content-Encoding": "gzip" } : {}) });
      if (path !== "/") return await trickle(response, small ?? found);
      const page = found.toString().replace("<head>", '<head><script src="/desk.js"></script>');
      const at = pauseAfter ? page.indexOf(pauseAfter) + pauseAfter.length : page.length;
      response.write(page.slice(0, at));
      if (at < page.length) await waiting.get(NOTHING);
      response.end(page.slice(at));
    } catch {
      response.writeHead(404).end();
    }
  });
  await new Promise<void>((ready) => server.listen(0, "127.0.0.1", ready));
  address = `http://127.0.0.1:${(server.address() as { port: number }).port}/`;
}

after(async () => {
  if (!running) return; // --test-name-pattern found nothing here.
  for (const browser of browsers.values()) await browser.close();
  server.close();
  server.closeAllConnections();
  await rm(folder, { recursive: true, force: true });
});

/** As a slow line brings a file: piece by piece, and each waits for those of the other files. */
async function trickle(response: ServerResponse, file: Buffer) {
  for (let at = 0; pace && at < file.length; at += 2048) {
    freeAt = Math.max(performance.now(), freeAt) + 2048 / pace;
    await pause(freeAt - performance.now());
    response.write(file.subarray(at, at + 2048));
  }
  response.end(pace ? undefined : file);
}

async function launch(engine: string): Promise<Browser> {
  let playwright;
  try {
    playwright = createRequire(import.meta.url)("playwright");
  } catch {
    throw new Error("These tests need Playwright: npm install --no-save playwright && npx playwright install chromium webkit");
  }
  return playwright[engine].launch(engine === "chromium" ? { args: ["--enable-unsafe-swiftshader"] } : {}); // It draws in 3D without a graphics chip as well.
}

/** `hold`: files that aren't sent before `until`. `half`: the page itself stops after these words until then, as when a packet is lost.
 *  `lose`: files that don't come through the first time, or with `never` until the page is loaded again. `line`: what the browser says of the connection.
 *  `slow`: the page's files come at so many kilobytes a second. `part`: the end of the address. `draws3D`: the page keeps WebGL. */
type Visit = {
  size?: Size; hold?: RegExp; until?: Promise<void>; half?: string; lose?: RegExp; never?: boolean; api?: Record<string, unknown>;
  line?: { saveData?: boolean; effectiveType?: string }; slow?: number; part?: string; draws3D?: boolean;
};

/** One test in each browser of BROWSERS, such as "chromium,webkit". Chromium alone if it isn't set. */
export function inBrowser(name: string, run: (open: (visit?: Visit) => Promise<Page>) => Promise<void>) {
  for (const engine of (process.env.BROWSERS || "chromium").split(",")) {
    test(`${name} (${engine})`, { timeout: 60_000 }, async () => {
      await (running ??= start());
      if (!browsers.has(engine)) browsers.set(engine, await launch(engine));
      const pages: { close(): Promise<void> }[] = [];
      try {
        await run(async ({ size = "phone", hold, until, half = "", lose, never = false, api = {}, line, slow = 0, part = "", draws3D = false } = {}) => {
          asked.length = 0;
          answers.clear();
          waiting.clear();
          answers.set("/api/rates/PAB", RATES);
          for (const [path, answer] of Object.entries(api)) answers.set(path, answer);
          pauseAfter = half;
          if (until) waiting.set(half ? NOTHING : hold!, until);
          losing = lose;
          forGood = never;
          pace = slow;
          const page = await browsers.get(engine)!.newPage({ viewport: SIZES[size], hasTouch: size.includes("phone") });
          pages.push(page);
          if (draws3D) await page.addInitScript(() => void ((window as any).draws3D = true), undefined);
          if (line) await page.addInitScript((told) => Object.defineProperty(Navigator.prototype, "connection", { value: told, configurable: true }), line);
          await page.goto(address + part, { waitUntil: "commit" });
          return page;
        });
      } finally {
        for (const page of pages) await page.close();
      }
    });
  }
}

export const pause = (ms: number) => new Promise<void>((done) => setTimeout(done, ms));

/** Asks the page until the answer is empty: what is still wrong. */
export async function settles<A>(page: Page, wrong: (given: A) => string, given?: A, seconds = 4) {
  const end = Date.now() + seconds * 1000;
  let still = "";
  do {
    still = await page.evaluate(wrong, given).catch((cause: Error) => {
      if (/context was destroyed/.test(cause.message)) return "the page is being loaded again";
      throw cause;
    });
    if (!still) return;
    await pause(50);
  } while (Date.now() < end);
  assert.fail(still);
}

type Message = Record<string, unknown>;
const TRANSFER: Message[] = JSON.parse(await readFile(join(HERE, "transfer.json"), "utf8"));
const ENDS = TRANSFER.flatMap((message, at) => (message.type === "state" && message.state === "listening" ? [at + 1] : []));

/** What the server sent in one part of a call that ended in a transfer: 0 is his greeting, 1 the ID, 2 the price and the read-back, 3 the yes. */
export const part = (n: number): Message[] => TRANSFER.slice(n ? ENDS[n - 1] : 0, ENDS[n]);

export const says = (page: Page, messages: Message[]) => page.evaluate((given) => (window as any).desk.says(given), messages);

/** Until the page has called the server. It connects a little earlier, while the browser asks about the microphone. */
export const rings = (page: Page) => settles(page, () => ((window as any).desk.line?.readyState === 1 && (window as any).desk.line.onmessage ? "" : "the page hasn't called the server"));

/** Press the button, and he picks up. `ready` changes what the server says first. */
export async function startCall(page: Page, ready: Message = {}) {
  await settles(page, () => {
    const button = document.querySelector(".start-row .primary");
    if (!button) return "there is no button to start a call";
    // Clicked while it slides in, Playwright would scroll the page and try again, and the call wouldn't begin at the top.
    const slides = document.getAnimations().filter(({ effect, playState }) => playState === "running" && effect!.getComputedTiming().endTime !== Infinity && (effect as KeyframeEffect).target?.contains(button));
    return slides.length ? "the button to start a call is still moving" : "";
  });
  await page.click(".start-row .primary");
  await rings(page);
  await says(page, [{ type: "ready", seconds: 300, quote_seconds: 90, mode: "live", mic: true, closed: "", opens: "2026-12-26T00:00:00Z", ...ready }]);
}
