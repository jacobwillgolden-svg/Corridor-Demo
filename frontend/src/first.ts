import "./first.css";
import accents from "./fonts/accents.woff2?url";
import medium from "./fonts/mono-medium.woff2?url";
import mono from "./fonts/mono-regular.woff2?url";
import text from "./fonts/text.woff2?url";

/** The page's first lines of script. The build puts them into the head of index.html (plugins/first-screen.ts), so they run before there
 *  is a button to press and before any other file is here: a tap is answered at once, and what a call needs is fetched before the rest
 *  of the page. Nothing may be imported here that another part uses too, or this would wait for a file as well. */

/** The files' names, from the build. `call` is what a call needs, `page` all of the first screen, its own part last. */
declare const FILES: { call: string[]; page: string[]; rules: string[] };
const { call, page, rules } = import.meta.env.DEV ? { call: ["/src/early.ts"], page: ["/src/main.tsx"], rules: [] } : FILES;

if (performance.now() > 600) document.documentElement.classList.add("late"); // No entrance then: the words have been waited for long enough.

const coming: Record<string, Promise<unknown>> = {}; // By file. The page needs what a call needs as well.
/** On a weak connection now and then a file doesn't come through, so it's asked for again. It is imported only once it is here: Safari never
 *  asks again for a script that has failed once. */
async function fetched(files: string[]): Promise<any> {
  await Promise.all(files.map((file) => (coming[file] ??= here(file))));
  return import(/* @vite-ignore */ files.at(-1)!);
}

async function here(file: string) {
  for (const wait of [500, 1000, 2000, 4000, 8000]) {
    try {
      const found = await fetch(file, { signal: AbortSignal.timeout(20_000), priority: "high" } as RequestInit);
      if (found.ok) return await found.arrayBuffer();
    } catch {
      // Once more, in a moment.
    }
    await new Promise((done) => window.setTimeout(done, wait));
  }
  throw new Error(`${file} didn't come through.`);
}

// Whether he can listen now. The answer is tiny, so it comes before the files, which would hold it up.
window.hours = fetch("/api/hours");
window.hours.catch(() => undefined);

const styled = rules.map(async (href) => {
  await here(href);
  await new Promise((done) => {
    const sheet = document.createElement("link");
    sheet.rel = "stylesheet";
    sheet.href = href;
    sheet.onload = sheet.onerror = done;
    document.head.append(sheet);
  });
});
const early: Promise<typeof import("./early")> = fetched(call);
const app: Promise<typeof import("./main")> = fetched(page);
const whole = new Promise((done) => (document.readyState === "loading" ? document.addEventListener("DOMContentLoaded", done) : done(null)));
const drawn = app.then(async ({ start }) => {
  await Promise.all([...styled, whole]);
  start();
});

/** The card for a call that begins before the page is up. */
const card = () => document.getElementById("calling")!;
const words = () => card().querySelector("p")!;
const end = () => card().querySelector("button")!;
function says(text: string, button: string, act: () => void) {
  words().textContent = text;
  end().textContent = button;
  end().onclick = act;
  card().hidden = !text;
}

let calling = false;
let lost = false; // The rest of the page won't come any more.
let turned = -Infinity; // When the button and the card last changed places.

/** Until the page is up (`data-up`), the button is ours. */
document.addEventListener(
  "click",
  (event) => {
    if ("up" in document.documentElement.dataset) return;
    const start = (event.target as Element).closest(".start-row .primary");
    // The second half of a double tap can land on "End call".
    if (performance.now() - turned < 500 || (start && calling)) return event.stopPropagation();
    if (!start) return;
    event.stopPropagation();
    calling = true;
    turned = performance.now();
    let over = false;
    const sound = new AudioContext(); // In the tap itself: a phone gives no sound to one that is made later.
    void sound.resume().catch(() => undefined);
    const line = new WebSocket(`${window.location.origin.replace("http", "ws")}/ws/call`); // It takes a second on a weak line.
    says("Calling the desk…", "End call", () => {
      over = true; // What a call needs isn't here yet, so there is nobody to hang up on.
      line.close();
      void sound.close();
      done("");
    });
    early.then(({ begin }) => over || begin(sound, line, words(), end(), done)).catch(broken);
  },
  true,
);

/** The call is over before the page is up. `why`: what to say about it, or nothing. */
function done(why: string) {
  if (!card()) return; // The page has just taken over.
  calling = false;
  turned = performance.now();
  if (lost) return broken();
  says(why, "Close", () => says("", "", () => undefined));
}

function broken() {
  says("Not all of the page came through. Check your connection, then load it again.", "Load it again", () => window.location.reload());
}
drawn.catch(() => {
  lost = true;
  if (!calling && !card().hidden) broken(); // A call that is on isn't disturbed.
});

/** The words are there in the phone's own letters. On a slow line ours come after what a call needs. */
function letters() {
  const add = (family: string, file: string, more: FontFaceDescriptors) =>
    document.fonts.add(new FontFace(family, `url(${file})`, { display: "swap", ...more }));
  add("Inter", text, { weight: "400 700", unicodeRange: "U+0020-007E,U+00A0,U+00B7,U+00D7,U+2013-2014,U+2018-2019,U+201C-201D,U+2022,U+2026,U+20BF,U+2190-2193,U+21C5" });
  add("Inter", accents, { weight: "400 700", unicodeRange: "U+00A1-00B6,U+00B8-00D6,U+00D8-00FF,U+0100-017F,U+20A6,U+20AA,U+20AC,U+20B9,U+2122" });
  add("Corridor Mono", mono, { weight: "400" });
  add("Corridor Mono", medium, { weight: "500" });
}
const [visit] = performance.getEntriesByType("navigation") as PerformanceNavigationTiming[];
const told = (navigator as { connection?: { saveData?: boolean; effectiveType?: string } }).connection;
const slow = !visit || visit.responseStart - visit.requestStart > 150 || told?.saveData || /[23]g/.test(told?.effectiveType ?? "");
if (slow) drawn.then(letters, letters);
else letters();
