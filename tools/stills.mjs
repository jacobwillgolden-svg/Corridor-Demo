/** Photographs the page's 3D scenes for frontend/src/stills/: what a visitor sees until a scene is there, or in its place on a poor
 *  connection. Run it again when a scene changes:
 *
 *      cd frontend && npm install --no-save playwright sharp && npx playwright install chromium
 *      node ../tools/stills.mjs            # all of them
 *      node ../tools/stills.mjs hero cube  # some
 */
import { mkdir, mkdtemp, readFile, rm } from "node:fs/promises";
import { createServer } from "node:http";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { extname, join, resolve } from "node:path";

const FRONTEND = resolve(import.meta.dirname, "../frontend"), OUT = join(FRONTEND, "src/stills");
const load = createRequire(join(FRONTEND, "package.json"));
const { build } = await import(load.resolve("vite"));
const { chromium } = load("playwright"), sharp = load("sharp");

const folder = await mkdtemp(join(tmpdir(), "corridor-stills-"));
await build({ root: FRONTEND, logLevel: "error", build: { outDir: folder, emptyOutDir: true } });
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".svg": "image/svg+xml" };
const desk = (await readFile(join(FRONTEND, "test/page/desk.js"), "utf8")).replace(/\/\/ The scenes take most[\s\S]*?\n {2}};\n/, "");
const server = createServer(async (request, response) => {
  const path = new URL(request.url, "http://page").pathname;
  if (path === "/desk.js") return response.writeHead(200, { "Content-Type": TYPES[".js"] }).end(desk);
  try {
    const found = await readFile(join(folder, path === "/" ? "index.html" : path));
    response.writeHead(200, { "Content-Type": TYPES[extname(path) || ".html"] ?? "application/octet-stream" });
    response.end(path === "/" ? found.toString().replace("<head>", '<head><script src="/desk.js"></script>') : found);
  } catch {
    response.writeHead(404).end();
  }
});
await new Promise((ready) => server.listen(0, "127.0.0.1", ready));
const address = `http://127.0.0.1:${server.address().port}/`;

const PHONE = { width: 390, height: 664 }, WIDE = { width: 1440, height: 810 };
const only = (what) => `
  html, body, #root, .page, .hero, .band, .rule-band { background: none !important; }
  .page *, .hero::after { visibility: hidden !important; }
  ${what} { visibility: visible !important; opacity: 1 !important; mask: none !important; -webkit-mask: none !important; }`;
const call = async (page) => {
  await page.click(".start-row .primary");
  await page.waitForFunction(() => window.desk.line?.readyState === 1);
  await page.evaluate(() => window.desk.says([{ type: "ready", mode: "live", mic: true }, { type: "agent", text: "Payments desk." }, { type: "state", state: "speaking" }, { type: "turn" }, { type: "state", state: "listening" }]));
};
const down = (page) => page.evaluate(() => document.querySelector(".hero-canvas").scrollIntoView({ block: "end", behavior: "instant" }));
const globe = async (page) => {
  await page.locator("#regulators").waitFor();
  await page.evaluate(() => document.querySelector(".regulators-globe").scrollIntoView({ block: "center", behavior: "instant" }));
  await page.waitForTimeout(6000);
};

/** What to photograph: the box of `of`, with only `what` in it. `width` is the picture's, in pixels. */
const SHOTS = {
  hero: [
    { name: "hero-phone", size: PHONE, of: ".hero-canvas", what: ".hero-canvas", width: 680, first: down },
    { name: "hero-wide", size: WIDE, of: ".hero-canvas", what: ".hero-canvas", width: 1440 },
    { name: "call-phone", size: PHONE, of: ".hero-canvas", what: ".hero-canvas, .money-globe, .money-globe *", width: 680, first: call },
    { name: "call-wide", size: WIDE, of: ".hero-canvas", what: ".hero-canvas, .money-globe, .money-globe *", width: 1440, first: call },
  ],
  globe: [
    { name: "globe-phone", size: PHONE, of: ".regulators-globe", what: ".regulators-globe, .regulators-globe *", width: 780, first: globe },
    { name: "globe-wide", size: WIDE, of: ".regulators-globe", what: ".regulators-globe, .regulators-globe *", width: 1000, first: globe },
  ],
};

async function save(name, picture) {
  const avif = await picture.clone().avif({ quality: 48, effort: 6 }).toFile(join(OUT, `${name}.avif`));
  const webp = await picture.clone().webp({ quality: 68, alphaQuality: 80, effort: 6 }).toFile(join(OUT, `${name}.webp`)); // For Safari before 16.
  console.log(`${name}: ${avif.width} x ${avif.height}, avif ${(avif.size / 1000).toFixed(1)} kB, webp ${(webp.size / 1000).toFixed(1)} kB`);
}

/** A shadow of a picture, a few hundred bytes, for the page itself: it is there before any file is (.hero-soft in first.css). */
async function shadow(name, picture) {
  const { size } = await picture.clone().resize({ width: 32 }).webp({ quality: 30, alphaQuality: 40, effort: 6 }).toFile(join(OUT, `${name}.webp`));
  console.log(`${name}: ${size} bytes`);
}

async function photograph(browser, { name, size, of, what, width, first }) {
  // With less motion asked for, the scenes stand still in their finished state.
  const page = await browser.newPage({ viewport: size, deviceScaleFactor: 2, reducedMotion: "reduce" });
  await page.goto(address, { waitUntil: "load" });
  await page.waitForFunction(() => "up" in document.documentElement.dataset);
  await first?.(page);
  await page.waitForTimeout(6000);
  await page.addStyleTag({ content: only(what) });
  await page.waitForTimeout(300);
  const box = await page.locator(of).first().boundingBox();
  const picture = sharp(await page.screenshot({ clip: box, omitBackground: true }));
  await save(name, picture.clone().resize({ width }));
  if (name.startsWith("hero")) await shadow(name.replace("hero", "soft"), picture);
  await page.close();
}

const wanted = process.argv.slice(2);
const asked = (group) => !wanted.length || wanted.includes(group);
await mkdir(OUT, { recursive: true });
const browser = await chromium.launch({ args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"] });
const shots = Object.entries(SHOTS).flatMap(([group, some]) => (asked(group) ? some : []));
await Promise.all([0, 1].map(async () => { for (let shot; (shot = shots.shift()); ) await photograph(browser, shot); }));
await browser.close();
server.close();
if (asked("cube")) {
  // The cube stands still in a picture of its own already, and the bridge at the end is one.
  const cube = sharp(join(FRONTEND, "../design/break/cubes.webp"));
  await save("cube-phone", cube.clone().resize({ width: 780 }));
  await save("cube-wide", cube.clone().resize({ width: 1440 }));
  await sharp(join(FRONTEND, "../design/break/bridge.webp")).resize({ width: 1200 }).webp({ quality: 66, effort: 6 }).toFile(join(OUT, "bridge.webp"));
}
await rm(folder, { recursive: true, force: true });
