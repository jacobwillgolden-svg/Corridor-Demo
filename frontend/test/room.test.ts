/** How the page judges a connection by its own files. */
import assert from "node:assert/strict";
import { mock, test } from "node:test";

type File = { name?: string; at?: number; connect?: number; answer: number; kB: number; ms: number; cached?: number };

/** What the browser tells of the page's files: `connect` there and back on a new connection, `answer` until the first byte, `ms` from there to the last. */
function files(list: File[]) {
  return list.map(({ name = "/assets/a.js", at = 0, connect = 0, answer, kB, ms, cached }) => ({
    name, entryType: name === "/" ? "navigation" : "resource", connectStart: at, secureConnectionStart: at + connect, connectEnd: at + 2 * connect,
    requestStart: at + 2 * connect, responseStart: at + 2 * connect + answer, responseEnd: at + 2 * connect + answer + ms,
    transferSize: cached ?? kB * 1000 + 300, encodedBodySize: kB * 1000,
  }));
}
let cases = 0;
async function judged(list: File[], connection?: object, told = files(list) as { entryType: string }[]) {
  performance.getEntriesByType = ((type: string) => told.filter((file) => file.entryType === type)) as unknown as typeof performance.getEntriesByType;
  Object.defineProperty(globalThis.navigator, "connection", { value: connection, configurable: true });
  const { line } = (await import(`../src/ui/room.ts?${++cases}`)) as typeof import("../src/ui/room.ts");
  return line();
}
const PAGE = { name: "/", kB: 7 };

test("a good connection gets everything, a weak one the scenes later, and a very weak one pictures", async () => {
  assert.equal(await judged([{ ...PAGE, connect: 60, answer: 70, ms: 5 }, { at: 200, answer: 65, kB: 80, ms: 110 }]), "good");
  assert.equal(await judged([{ ...PAGE, connect: 300, answer: 320, ms: 5 }, { at: 950, answer: 310, kB: 80, ms: 900 }]), "weak");
  assert.equal(await judged([{ ...PAGE, connect: 90, answer: 100, ms: 40 }, { at: 300, answer: 95, kB: 80, ms: 1000 }]), "weak", "near, and slow");
  assert.equal(await judged([{ ...PAGE, connect: 600, answer: 620, ms: 90 }, { at: 1900, answer: 610, kB: 80, ms: 2600 }]), "poor");
});

test("a server far away on a fast connection isn't a weak line", async () => {
  assert.equal(await judged([{ ...PAGE, connect: 220, answer: 230, ms: 2 }, { at: 700, answer: 225, kB: 85, ms: 230 }]), "good");
});

test("a little is enough to tell that a connection is thin, but not that it's very thin", async () => {
  const page = { ...PAGE, connect: 60, answer: 62, ms: 5 };
  assert.equal(await judged([page, { at: 200, answer: 62, kB: 13, ms: 20 }]), "good");
  assert.equal(await judged([{ ...page, ms: 310 }]), "weak");
  assert.equal(await judged([{ ...page, ms: 310 }, { at: 500, answer: 62, kB: 13, ms: 580 }]), "weak");
});

test("how fast the connection brought the page is known once there is enough of it", async () => {
  const brought = async (list: File[]) => {
    await judged(list);
    return Math.round(((await import(`../src/ui/room.ts?${cases}`)) as typeof import("../src/ui/room.ts")).brought());
  };
  assert.equal(await brought([{ ...PAGE, connect: 300, answer: 320, ms: 5 }]), 0, "the page alone says nothing");
  assert.equal(await brought([{ ...PAGE, connect: 300, answer: 320, ms: 5 }, { at: 950, answer: 310, kB: 80, ms: 995 }]), 87);
});

test("the time that a visitor reads isn't the connection's", async () => {
  const later = [4_400, 9_500, 11_300, 21_400].map((at) => ({ at, answer: 42, kB: 40, ms: 60 }));
  assert.equal(await judged([{ ...PAGE, connect: 40, answer: 42, ms: 1 }, { at: 100, answer: 40, kB: 80, ms: 0, cached: 0 }, ...later]), "good");
});

test("a file from the browser's cache says nothing of the connection", async () => {
  const weak = [{ ...PAGE, connect: 300, answer: 320, ms: 5 }, { at: 950, answer: 310, kB: 80, ms: 900 }];
  for (const cached of [0, 300]) { // Safari counts 300 bytes for each.
    const again = [0.09, 0.19, 0.6, 8, 58].map((kB) => ({ at: 2_500, answer: 1, kB, ms: 0, cached }));
    assert.equal(await judged([...weak, ...again]), "weak");
  }
  const known = { ...PAGE, connect: 300, answer: 310, ms: 0, cached: 300 }; // A second visit: the page hasn't changed.
  assert.equal(await judged([known]), "weak");
  assert.equal(await judged([{ ...known, connect: 600 }, { name: "/api/hours", at: 1_900, answer: 605, kB: 0.052, ms: 0 }]), "poor");
});

test("a server that has to wake up isn't far away", async () => {
  assert.equal(await judged([{ ...PAGE, connect: 50, answer: 4_000, ms: 2 }]), "good");
  const old = { ...PAGE, answer: 4_000, ms: 2 };
  assert.equal(await judged([old]), "poor", "on an old connection that can't be told apart yet");
  assert.equal(await judged([old, { name: "/api/hours", at: 4_100, answer: 45, kB: 0.052, ms: 0 }]), "good", "and a moment later it can");
});

test("Safari says next to nothing of what it had in its cache", async () => {
  const nothing = { connectStart: 0, secureConnectionStart: 0, connectEnd: 0, requestStart: 0, responseStart: 0, transferSize: 300, encodedBodySize: 0 };
  const page = (ms: number) => ({ ...nothing, name: "/", entryType: "navigation", responseEnd: ms });
  const cached = { ...nothing, name: "/assets/a.js", entryType: "resource", connectStart: 1_727, connectEnd: 1_727, requestStart: 1_727, responseEnd: 1_738 };
  const hours = (ms: number) => files([{ name: "/api/hours", at: 1_718, answer: ms, kB: 0.07, ms: 5 }])[0];
  assert.equal(await judged([], undefined, [page(1_729), cached]), "poor", "it took long to be here at all");
  assert.equal(await judged([], undefined, [page(1_729), cached, hours(611)]), "poor");
  assert.equal(await judged([], undefined, [page(950), cached, hours(310)]), "weak");
  assert.equal(await judged([], undefined, [page(190), cached, hours(62)]), "good");
});

test("a connection over HTTP/3, which greets and locks in one go, isn't near because of that", async () => {
  const over3 = (list: File[]) => files(list).map((file) => ({ ...file, secureConnectionStart: file.connectStart }));
  assert.equal(await judged([], undefined, over3([{ ...PAGE, at: 20, connect: 150, answer: 310, ms: 5 }])), "weak");
  assert.equal(await judged([], undefined, over3([{ ...PAGE, at: 20, connect: 30, answer: 65, ms: 5 }])), "good");
});

test("on a slow phone the building of a scene lets a call go first, but not for ever", async () => {
  Object.assign(globalThis, { window: globalThis });
  let now = 1_000;
  const clock = mock.method(performance, "now", () => now);
  const { called, isUp, rest, starts } = (await import(`../src/ui/room.ts?${++cases}`)) as typeof import("../src/ui/room.ts");
  const comesUpIn = (ms: number) => (starts(), (now += ms), isUp());
  const goesOn = () => Promise.race([rest().then(() => true), new Promise((later) => setTimeout(later, 60, false))]);
  try {
    comesUpIn(30);
    called(true);
    assert.equal(await goesOn(), true, "a good phone does both");
    comesUpIn(200);
    called(true);
    assert.equal(await goesOn(), false);
    called(false);
    assert.equal(await goesOn(), true, "he was heard");
    called(true);
    now += 7_000;
    assert.equal(await goesOn(), true, "nobody picks up");
  } finally {
    called(false);
    clock.mock.restore();
  }
});

test("files that came together are counted once", async () => {
  const three = [0, 1, 2].map((n) => ({ name: `/assets/${n}.js`, at: 200, answer: 65, kB: 40, ms: 150 }));
  assert.equal(await judged([{ ...PAGE, connect: 60, answer: 65, ms: 3 }, ...three]), "good");
});

test("what the browser knows itself comes first", async () => {
  const fine = [{ ...PAGE, connect: 60, answer: 70, ms: 5 }, { at: 200, answer: 65, kB: 80, ms: 110 }];
  assert.equal(await judged(fine, { saveData: true }), "poor");
  assert.equal(await judged(fine, { effectiveType: "2g" }), "poor");
  assert.equal(await judged(fine, { effectiveType: "3g" }), "weak");
  assert.equal(await judged(fine, { effectiveType: "4g" }), "good");
});
