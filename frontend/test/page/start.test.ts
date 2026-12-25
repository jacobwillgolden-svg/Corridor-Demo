// From frontend/: npm run test:page
import assert from "node:assert/strict";
import { inBrowser, part, rings, says, settles, SIZES, startCall, type Size } from "./page.ts";

inBrowser("on a slow line the words and the button don't wait for the 3D library", async (open) => {
  let arrives = () => {};
  const page = await open({ hold: /three/, until: new Promise((done) => (arrives = done)) });
  try {
    await startCall(page);
    await says(page, part(0));
    await settles(page, () => (document.querySelector(".caption-text")?.textContent?.includes("Who's calling?") ? "" : "his greeting isn't there"));
  } finally {
    arrives();
  }
  await settles(page, () => (document.querySelector(".hero .fallback") ? "" : "the scene doesn't come once its library is there"));
});

for (const size of (Object.keys(SIZES) as Size[]).filter((size) => size !== "phone on its side")) {
  inBrowser(`without scrolling it's clear what this is, what is made up and what to press, ${size}`, async (open) => {
    const page = await open({ size });
    await settles(page, () => {
      const whole = (what: string) => {
        const { top, bottom, height } = document.querySelector(what)!.getBoundingClientRect();
        return height > 0 && top >= 0 && bottom <= innerHeight;
      };
      if (!document.querySelector(".start-row .primary")) return "the page isn't there";
      const line = document.querySelector(".hero-line")!.textContent!;
      const missing = Object.entries({ "that he is an AI": /\bAI\b/, "that the money is made up": /made up/, "that typing will do": /\btype\b/ }).filter(([, words]) => !words.test(line));
      if (missing.length) return `the first lines don't say ${missing.map(([what]) => what).join(", or ")}`;
      return [".hero h1", ".hero-line", ".start-row .primary"].filter((what) => !whole(what)).map((what) => `${what} isn't whole on the screen`).join(", ");
    });
  });

  inBrowser(`the headline is on two lines, ${size}`, async (open) => {
    const page = await open({ size });
    await settles(page, () => {
      const lines = [...document.querySelectorAll<HTMLElement>(".hero h1 span")].map((span) => Math.round(span.offsetHeight / parseFloat(getComputedStyle(span).lineHeight)));
      return lines.join() === "1,1" ? "" : `"Send money" and "by talking" take ${lines.join(" and ") || "no"} lines`;
    });
  });
}

inBrowser("a call can be started before the page around it is here, and goes on in it", async (open) => {
  let arrives = () => {};
  const page = await open({ hold: /assets\/(react|page)-/, until: new Promise((done) => (arrives = done)) });
  try {
    await settles(page, () => (document.querySelector(".start-row .primary") ? "" : "there is no button to start a call"));
    await page.click(".start-row .primary");
    await rings(page);
    await says(page, [{ type: "ready", seconds: 300, quote_seconds: 90, mode: "live", mic: true, closed: "", opens: "2026-12-26T00:00:00Z" }, ...part(0)]);
    await settles(page, () => (/Who's calling\?/.test(document.querySelector("#calling")?.textContent ?? "") ? "" : "his greeting isn't there"));
  } finally {
    arrives();
  }
  await settles(page, () => {
    const now = [".live", ".state", ".caption-text"].map((what) => document.querySelector(what)?.textContent).join(" / ");
    return document.querySelector("#calling") || !/^Live \/ Your turn \/ Payments desk/.test(now) ? `the call isn't on the page: "${now}"` : "";
  });
  await page.fill("#caller-text", "What's my balance?");
  await page.keyboard.press("Enter");
  await settles(page, () => ((window as any).desk.sent.at(-1).text === "What's my balance?" ? "" : "the line wasn't sent"));
  assert.equal(await page.evaluate(() => (window as any).desk.sent.filter((message: any) => message.type === "start").length), 1, "one call, not two");
});

inBrowser("a call that is started early can be ended before the page is here", async (open) => {
  let arrives = () => {};
  const page = await open({ hold: /assets\/(react|page)-/, until: new Promise((done) => (arrives = done)) });
  try {
    await settles(page, () => (document.querySelector(".start-row .primary") ? "" : "there is no button to start a call"));
    await page.click(".start-row .primary");
    await rings(page);
    await page.click("#calling button");
    await settles(page, () => ((window as any).desk.sent.at(-1).type === "hangup" ? "" : "he wasn't told that the call is over"));
  } finally {
    arrives();
  }
  await settles(page, () => (document.documentElement.dataset.up === "" && !document.querySelector("#calling, .call-panel") ? "" : "the start page isn't back"));
});

inBrowser("the first screen doesn't change when the rest of the page comes to it", async (open) => {
  for (const size of ["phone", "laptop"] as Size[]) {
    let arrives = () => {};
    const page = await open({ size, hold: /assets\//, until: new Promise((done) => (arrives = done)) });
    const places = () => page.evaluate(() => [".brand", ".hero h1", ".hero-line", ".recorded-line", ".start-row .primary", ".to-record", ".sim-note"].map((what) => {
      const element = document.querySelector<HTMLElement>(what)!, { color, fontSize, fontWeight, backgroundColor } = getComputedStyle(element);
      return [what, element.offsetTop, element.offsetHeight, color, fontSize, fontWeight, backgroundColor].join(" ");
    }));
    await settles(page, () => (document.querySelector(".start-row .primary") ? "" : "there is no first screen"));
    const before = await places();
    arrives();
    await settles(page, () => (document.documentElement.dataset.up === "" ? "" : "the page doesn't come up"));
    await page.evaluate(() => document.fonts.ready.then(() => undefined));
    assert.deepEqual(await places(), before);
  }
});
