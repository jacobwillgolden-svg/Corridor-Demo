/** One call in a real browser: how soon he says hello, and every hole in his voice.
 *
 *     node evals/whole-lines/in_a_browser.cjs http://10.77.0.1:8000/ "My ID is CUST-1001 and the last four is 4412" "Send 50 dollars to Maria Gonzalez in Panama"
 *
 * Needs Playwright. The caller types, one line after each of his, so that nothing but the connection can break him off. For a weak line both
 * ends stand in the rooms of phone_line.py: `ip netns exec desk <our server, with whatever speaks for him>` and `ip netns exec phone node ...`. */
const { mkdtempSync, writeFileSync } = require("node:fs");
const { tmpdir } = require("node:os");
const { join } = require("node:path");
const { chromium } = require("playwright");

const [url, ...says] = process.argv.slice(2);
const { hostname } = new URL(url);
const HERE = "desk.localhost"; // A browser gives a page the microphone only over https, or under a name like this.
const LONGEST = 70; // Seconds for one of his lines.

/** Runs in the page before anything else: writes down when each piece of his voice is heard, and what the server says. */
function watch() {
  const log = (window.heardSoFar = []);
  const now = () => performance.now() / 1000;
  const make = AudioContext.prototype.createBufferSource;
  AudioContext.prototype.createBufferSource = function () {
    const source = make.call(this);
    const [start, stop] = [source.start.bind(source), source.stop.bind(source)];
    const piece = { kind: "sound", at: 0, from: 0, lasts: 0 };
    source.start = (when = 0, ...more) => {
      piece.from = Math.max(when, this.currentTime);
      piece.at = now() + piece.from - this.currentTime;
      piece.lasts = source.buffer.duration;
      log.push(piece);
      start(when, ...more);
    };
    source.stop = (when = 0) => {
      piece.lasts = Math.min(piece.lasts, Math.max(0, Math.max(when, this.currentTime) - piece.from));
      stop(when);
    };
    return source;
  };
  const Socket = window.WebSocket;
  window.WebSocket = class extends Socket {
    constructor(...given) {
      super(...given);
      log.push({ kind: "connected", at: now() });
      this.addEventListener("message", ({ data }) => typeof data === "string" && log.push({ kind: JSON.parse(data).type, at: now() }));
    }
    send(data) {
      if (typeof data === "string" && JSON.parse(data).type === "played") log.push({ kind: "played", at: now() });
      super.send(data);
    }
  };
}

(async () => {
  // A microphone in which it's silent, and no 3D scene: neither is what is measured here.
  const silence = join(mkdtempSync(join(tmpdir(), "silence-")), "silence.wav");
  const head = Buffer.alloc(44);
  head.write("RIFF", 0);
  head.writeUInt32LE(36 + 960_000, 4);
  head.write("WAVEfmt ", 8);
  [[16, 4], [1, 2], [1, 2], [48_000, 4], [96_000, 4], [2, 2], [16, 2]].reduce((at, [value, size]) => (head.writeUIntLE(value, at, size), at + size), 16);
  head.write("data", 36);
  head.writeUInt32LE(960_000, 40);
  writeFileSync(silence, Buffer.concat([head, Buffer.alloc(960_000)]));
  const args = ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", `--use-file-for-fake-audio-capture=${silence}`, "--disable-3d-apis"];
  args.push("--autoplay-policy=no-user-gesture-required", "--no-proxy-server", `--host-resolver-rules=MAP ${HERE} ${hostname}`);
  const browser = await chromium.launch({ args });
  const page = await (await browser.newContext({ viewport: { width: 390, height: 664 }, permissions: ["microphone"] })).newPage();
  await page.addInitScript(watch);
  await page.goto(url.replace(hostname, HERE), { waitUntil: "load", timeout: 120_000 });
  await page.waitForSelector(".start-row .primary", { timeout: 120_000 });
  await page.waitForTimeout(4_000);
  const tapped = await page.evaluate(() => performance.now() / 1000);
  await page.click(".start-row .primary");
  const count = (kind) => page.evaluate((wanted) => window.heardSoFar.filter((one) => one.kind === wanted).length, kind);
  for (let line = 0; line <= says.length; line++) {
    for (let waited = 0; waited < LONGEST * 10 && (await count("played")) <= line && !(await count("ended")); waited++) await page.waitForTimeout(100);
    const input = await page.$(".text-form input");
    if (line === says.length || !input) break;
    await page.waitForTimeout(800);
    await input.fill(says[line]);
    await input.press("Enter");
  }
  const log = await page.evaluate(() => window.heardSoFar);
  await page.click(".end").catch(() => {});
  await page.waitForSelector(".his-voice", { timeout: 5_000 }).catch(() => {});
  const about = await page.evaluate(() => document.querySelector(".his-voice p")?.textContent); // Whether it listened, and with what.
  await browser.close();

  const played = log.filter(({ kind }) => kind === "played").map(({ at }) => at);
  const pieces = log.filter(({ kind, lasts }) => kind === "sound" && lasts > 0.001).sort((one, other) => one.from - other.from);
  let from = tapped;
  for (const until of played) {
    const his = pieces.filter(({ at }) => at >= from && at < until + 0.05);
    const holes = [];
    for (let end = his[0]?.from, i = 0; i < his.length; end = Math.max(end, his[i].from + his[i].lasts), i++) if (his[i].from - end > 0.002) holes.push(his[i].from - end);
    const sum = (some) => some.reduce((all, one) => all + one, 0).toFixed(1);
    console.log(`he begins after ${his.length ? (his[0].at - from).toFixed(1) : "?"} s and speaks for ${sum(his.map(({ lasts }) => lasts))} s, with ${holes.length} holes of ${sum(holes)} s in all`);
    from = until;
  }
  console.log(`${played.length} of ${says.length + 1} lines were heard to the end, over ${log.filter(({ kind }) => kind === "connected").length} connections`);
  if (about) console.log(about);
})();
