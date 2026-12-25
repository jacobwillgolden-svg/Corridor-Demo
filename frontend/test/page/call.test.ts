// From frontend/: npm run test:page
import assert from "node:assert/strict";
import { inBrowser, part, pause, rings, says, settles, SIZES, startCall, type Size } from "./page.ts";

/** What it takes to answer him, as far as it isn't whole on the screen. `besides`: something else that has to be there by now. */
const offTheScreen = (besides?: string) =>
  besides && !document.querySelector(besides) ? `no ${besides}` : [".captions", ".suggest button", "#caller-text", ".end"]
    .map((what) => ({ what, ...document.querySelector(what)!.getBoundingClientRect().toJSON() }))
    .filter(({ top, bottom }) => top < 0 || bottom > innerHeight + 1)
    .map(({ what, top, bottom }) => `${what} is at ${Math.round(top)} to ${Math.round(bottom)} of ${innerHeight}`)
    .join(", ");

inBrowser("a line that is typed is sent, and after hanging up he can be called again", async (open) => {
  const page = await open();
  for (let call = 0; call < 2; call++) {
    await startCall(page);
    await says(page, part(0));
    await page.fill("#caller-text", "What's my balance?");
    await page.keyboard.press("Enter");
    await settles(page, () => ((window as any).desk.sent.at(-1).text === "What's my balance?" ? "" : "the line wasn't sent"));
    await settles(page, () => ((document.querySelector("#caller-text") as HTMLInputElement).value ? "the line is still in the text box" : ""));
    await page.click(".end");
    await settles(page, () => ((window as any).desk.sent.at(-1).type === "hangup" ? "" : "he wasn't told that the call is over"));
    await pause(600); // Sooner, it would be the second half of a double tap.
  }
});

for (const size of Object.keys(SIZES) as Size[]) {
  inBrowser(`his question and the buttons that answer it are on the screen at the read-back, ${size}`, async (open) => {
    const page = await open({ size });
    await startCall(page);
    await says(page, part(0));
    await settles(page, offTheScreen);
    if (size !== "phone on its side") assert.equal(await page.evaluate(() => scrollY), 0, "it all fits, so the page stays at its top");
    for (const n of [1, 2]) {
      await says(page, part(n));
      await settles(page, offTheScreen);
    }
    await settles(page, offTheScreen, ".quote-chart"); // It comes a moment later, and the call grows once more.
    await settles(page, () => (document.querySelector(".hero .fallback") ? "" : "there is no picture of the scene"));
    const scene = await page.evaluate(() => document.querySelector(".hero .fallback")!.getBoundingClientRect().top);
    if (SIZES[size].width >= 900) assert.ok(Math.abs(scene) < 1, "the scene keeps its place beside the call");
    await says(page, part(3));
    await settles(page, offTheScreen);
    await page.click(".end");
    await settles(page, () => (document.querySelector(".hero h1:not(.sr-only)") && scrollY === 0 ? "" : `the start page is scrolled by ${scrollY}`));
  });
}

inBrowser("somebody who reads further down during a call isn't pulled back to it", async (open) => {
  const page = await open();
  await startCall(page);
  await says(page, [...part(0), ...part(1)]);
  await page.evaluate(() => document.querySelector("#record")!.scrollIntoView({ behavior: "instant" }));
  await says(page, part(2));
  await settles(page, () => (document.querySelector(".quote-chart") ? "" : "no rate chart"));
  assert.ok(await page.evaluate(() => document.querySelector(".call-panel")!.getBoundingClientRect().bottom < 0));
});

// A scripted call has no voice: his answers are only written. The page told these visitors that he answers out loud.
for (const [why, ready] of Object.entries({
  "nobody can be heard here": { mode: "demo", mic: false, closed: "off" },
  "the day's free talking is used up": { mode: "backup", mic: false, closed: "site" },
  "this visitor's free talking is used up": { mode: "backup", mic: false, closed: "visitor" },
  "a script answers, and listens": { mode: "backup", mic: true },
})) {
  inBrowser(`a caller who will hear nothing is told to read his answers: ${why}`, async (open) => {
    const closed = "closed" in ready && ready.closed !== "off" ? ready.closed : "";
    const page = await open({ api: { "/api/hours": { mic: !closed, why: closed, opens: "2026-12-26T00:00:00Z" } } });
    if (closed) await settles(page, () => (/read/.test(document.querySelector(".hero-copy .notice")?.textContent ?? "") ? "" : "the start page doesn't say so"));
    await startCall(page, ready);
    await says(page, part(0));
    await settles(page, () => {
      const told = document.querySelector(".call-panel .notice")?.textContent ?? "";
      return /read/.test(told) && !/out loud/.test(told) ? "" : `the notice is "${told}"`;
    });
  });
}

inBrowser("a call that ended while the phone was locked says so when the phone is opened", async (open) => {
  const page = await open();
  await startCall(page);
  await says(page, [...part(0), ...part(1), ...part(2)]);
  await settles(page, () => (scrollY > 0 ? "" : "the call fits on the screen"));
  await says(page, [{ type: "ended", why: "line" }]);
  await settles(page, () => {
    const notice = document.querySelector(".hero-copy .notice");
    if (!/line dropped/.test(notice?.textContent ?? "")) return "the start page says nothing about it";
    return scrollY === 0 && notice!.getBoundingClientRect().bottom <= innerHeight ? "" : `it is out of sight, with the page scrolled by ${scrollY}`;
  });
  await pause(300);
  assert.equal(await page.evaluate(() => scrollY), 0);
});

inBrowser("sound that the browser holds back until a touch is asked for, and doesn't keep the call from starting", async (open) => {
  const page = await open();
  await page.evaluate(() => {
    const Sound = window.AudioContext;
    let touched = false;
    window.AudioContext = class extends Sound {
      constructor() {
        super();
        void super.suspend();
      }
      resume() {
        return touched ? super.resume() : new Promise<void>(() => {}); // As the standard has it: no answer until the sound may start.
      }
    };
    (window as any).touch = () => {
      touched = true;
      document.body.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true }));
    };
  });
  const asks = () => (/tap/i.test(document.querySelector(".call-panel .notice")?.textContent ?? "") ? "" : "nothing on the page says that a tap brings the sound");
  await startCall(page);
  await says(page, part(0).slice(0, 2));
  await page.evaluate(() => (window as any).desk.speaks(3));
  await settles(page, asks);
  await page.evaluate(() => (window as any).touch());
  await settles(page, () => (document.querySelector(".call-panel .notice") ? "the line is still there with the sound on" : ""));
});

inBrowser("the page asks for the microphone only until it has an answer, and gives the turn only after his greeting", async (open) => {
  const page = await open();
  const shows = (what: string[]) => {
    const now = [".caption-text", ".state"].map((one) => document.querySelector(one)?.textContent);
    return now.join() === what.join() ? "" : `the page says "${now.join('" and "')}", not "${what.join('" and "')}"`;
  };
  await settles(page, () => (document.querySelector(".start-row .primary") ? "" : "there is no button to start a call"));
  await page.evaluate(() => ((window as any).desk.microphone = "asking"));
  await page.click(".start-row .primary");
  await settles(page, shows, ["Allow the microphone, and he picks up.", "Waiting"]);
  await page.evaluate(() => (window as any).desk.allow());
  await settles(page, shows, ["Calling the desk…", "Waiting"]);
  await rings(page);
  await says(page, [{ type: "state", state: "listening" }, { type: "ready", mode: "live", mic: true }]);
  await settles(page, () => (document.querySelector(".live")?.textContent === "Live" ? "" : "he hasn't picked up"));
  await settles(page, shows, ["Calling the desk…", "Waiting"]);
  await says(page, part(0));
  await settles(page, () => (document.querySelector(".state")?.textContent === "Your turn" ? "" : "it isn't the caller's turn after the greeting"));
});

inBrowser("the start of a long answer can be reached with the keyboard", async (open) => {
  const page = await open();
  await startCall(page);
  await says(page, [...part(0), ...part(1), ...part(2)]);
  await settles(page, () => (document.querySelector(".captions")!.scrollTop > 0 ? "" : "the answer fits in its box"));
  await page.evaluate(() => (document.querySelector("#caller-text") as HTMLElement).focus());
  for (let tabs = 0; tabs < 12 && !(await page.evaluate(() => document.activeElement?.className.startsWith("captions"))); tabs++) await page.keyboard.press("Shift+Tab");
  assert.ok(await page.evaluate(() => document.activeElement?.getAttribute("aria-label")), "the box with his words can't be reached, or has no name");
  await page.keyboard.press("Home");
  await settles(page, () => (document.querySelector(".captions")!.scrollTop < 1 ? "" : "it doesn't scroll back to the start"));
});

for (const size of ["phone", "small phone", "phone on its side"] as Size[]) {
  inBrowser(`the notice that his voice is used up says until when, and pushes nothing off the screen, ${size}`, async (open) => {
    const page = await open({ size });
    await startCall(page);
    await says(page, [{ type: "no_voice", back: "2026-12-26T08:00:00Z" }, ...part(0)]);
    await settles(page, () => {
      const back = new Date("2026-12-26T08:00:00Z").toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }); // On the visitor's own clock.
      const told = document.querySelector(".call-panel .notice")?.textContent ?? "";
      return told.includes(`It's back at ${back}`) ? "" : `the notice is "${told}"`;
    });
    await settles(page, offTheScreen);
  });
}

inBrowser("a double tap neither ends the call it began nor begins another", async (open) => {
  const page = await open({ size: "small phone" });
  const calls = () => (document.querySelector(".call-panel") ? "a call" : "no call");
  // The second tap lands on whatever has taken the button's place. On a small phone that is the other button.
  const twice = async (first: string, then: string) => {
    await page.click(first);
    await page.evaluate((what) => (document.querySelector(what) as HTMLElement).click(), then);
    await pause(100);
  };
  await settles(page, () => (document.querySelector(".start-row .primary") ? "" : "there is no button to start a call"));
  await twice(".start-row .primary", ".end");
  assert.equal(await page.evaluate(calls), "a call");
  await rings(page);
  await pause(600);
  await twice(".end", ".start-row .primary");
  assert.equal(await page.evaluate(calls), "no call");
  await pause(600);
  await startCall(page); // A single tap still works right after.
});

// A screen reader reads out what changes in a status, but often not a status that comes with its words already in it.
inBrowser("a notice changes a status that was there before it, on the start page and in a call", async (open) => {
  const page = await open();
  await settles(page, () => (document.querySelector(".start-row .primary") ? "" : "there is no button to start a call"));
  await page.evaluate(() => {
    (window as any).region = document.querySelector(".page [role=status]");
    (window as any).desk.microphone = "refused";
  });
  const reads = (words: string) => {
    const region: Element | null = (window as any).region;
    return region?.isConnected && region.textContent!.includes(words) ? "" : `a screen reader isn't told "${words}"`;
  };
  await startCall(page);
  await settles(page, reads, "He can't reach your microphone.");
  await says(page, [{ type: "ended", why: "time" }]);
  await settles(page, reads, "That call reached its time limit.");
  assert.equal(await page.evaluate(() => document.querySelectorAll("[role=status]").length), 1, "and it's read out once");
});

inBrowser("a phone's keyboard makes room when the price comes", async (open) => {
  const page = await open();
  await startCall(page);
  await says(page, [...part(0), ...part(1)]);
  await page.evaluate(() => (document.querySelector("#caller-text") as HTMLElement).focus());
  await says(page, part(2));
  await settles(page, offTheScreen, ".quote-chart");
  const mouse = await page.evaluate(() => matchMedia("(pointer: fine)").matches); // Then no keyboard covers the page, and the caller types on.
  assert.equal(await page.evaluate(() => document.activeElement?.id === "caller-text"), mouse);
});
