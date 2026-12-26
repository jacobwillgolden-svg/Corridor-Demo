// From frontend/: npm run test:page
import assert from "node:assert/strict";
import { asked, inBrowser, part, pause, rings, says, settles, SIZES, startCall, type Size } from "./page.ts";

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
    await pause(600); // Any sooner, and it's the second half of a double tap.
    await page.click("#calling button");
    await settles(page, () => ((window as any).desk.sent.at(-1).type === "hangup" ? "" : "he wasn't told that the call is over"));
  } finally {
    arrives();
  }
  await settles(page, () => (document.documentElement.dataset.up === "" && !document.querySelector("#calling, .call-panel") ? "" : "the start page isn't back"));
});

inBrowser("End call counts also before the call's own code is here", async (open) => {
  let arrives = () => {};
  const page = await open({ hold: /assets\//, until: new Promise((done) => (arrives = done)) });
  try {
    await settles(page, () => (document.querySelector(".start-row .primary") ? "" : "there is no button to start a call"));
    await page.click(".start-row .primary");
    await settles(page, () => (/Calling the desk/.test(document.querySelector("#calling:not([hidden])")?.textContent ?? "") ? "" : "nothing answers the tap"));
    await pause(600);
    await page.click("#calling button");
    await settles(page, () => (document.querySelector("#calling:not([hidden])") ? "the card is still there" : ""));
  } finally {
    arrives();
  }
  await settles(page, () => (document.documentElement.dataset.up === "" ? "" : "the page doesn't come up"));
  await pause(300);
  assert.deepEqual(await page.evaluate(() => [(window as any).desk.sent, (window as any).desk.asked, !!document.querySelector(".call-panel")]), [[], 0, false], "nobody is called, and no microphone is asked for");
});

inBrowser("End call counts also while it isn't known yet whether he can listen", async (open) => {
  let arrives = () => {};
  const page = await open({ hold: /api\/hours|assets\/(react|page)-/, until: new Promise((done) => (arrives = done)) });
  try {
    await settles(page, () => (document.querySelector(".start-row .primary") ? "" : "there is no button to start a call"));
    await pause(500); // What a call needs is here then.
    const card = await page.evaluate(async () => {
      const press = (what: string) => document.querySelector<HTMLElement>(what)!.click();
      press(".start-row .primary");
      await new Promise((done) => setTimeout(done, 550));
      press("#calling button");
      return document.querySelector<HTMLElement>("#calling")!.hidden;
    });
    assert.ok(card, "the card is still there");
    await pause(600);
  } finally {
    arrives();
  }
  await settles(page, () => (document.documentElement.dataset.up === "" ? "" : "the page doesn't come up"));
  assert.deepEqual(await page.evaluate(() => [(window as any).desk.sent, (window as any).desk.asked, !!document.querySelector(".call-panel")]), [[], 0, false], "nobody is called, and no microphone is asked for");
});

inBrowser("the second half of a double tap doesn't end an early call, and after one that is over there can be another", async (open) => {
  let arrives = () => {};
  const page = await open({ size: "small phone", hold: /assets\/(react|page)-/, until: new Promise((done) => (arrives = done)) });
  const press = (what: string) => page.evaluate((what) => document.querySelector<HTMLElement>(what)!.click(), what);
  try {
    await settles(page, () => (document.querySelector(".start-row .primary") ? "" : "there is no button to start a call"));
    await press(".start-row .primary");
    await pause(150);
    await press("#calling button");
    await rings(page);
    await pause(500);
    await says(page, [{ type: "denied", text: "The line is full. Try again in a moment." }]);
    await settles(page, () => (/The line is full[\s\S]*Close/.test(document.querySelector("#calling:not([hidden])")?.textContent ?? "") ? "" : "it isn't said why he didn't pick up"));
    await pause(600);
    await press(".start-row .primary");
    await settles(page, () => ((window as any).desk.sent.filter((one: any) => one.type === "start").length === 2 ? "" : "he can't be called again"));
    await says(page, [{ type: "ready", mode: "live", mic: true, closed: "", opens: "" }, ...part(0)]);
  } finally {
    arrives();
  }
  await settles(page, () => (/Who's calling\?/.test(document.querySelector(".caption-text")?.textContent ?? "") && !document.querySelector("#calling") ? "" : "the second call isn't on the page"));
});

inBrowser("a file that is lost on the way is asked for again", async (open) => {
  const page = await open({ lose: /assets\/.*\.(js|css)$/ });
  await settles(page, () => (document.documentElement.dataset.up === "" ? "" : "the page doesn't come up"), undefined, 10);
  await startCall(page);
  await says(page, part(0));
  await settles(page, () => {
    const end = document.querySelector(".end")?.getBoundingClientRect();
    return end && document.elementFromPoint(end.x + end.width / 2, end.y + end.height / 2)?.closest(".end") ? "" : "End call is out of reach";
  });
});

inBrowser("a page whose files won't come is loaded once more by itself", async (open) => {
  const page = await open({ lose: /assets\/react-/, never: true, api: { "/api/hours": { mic: true, why: "", opens: "" } } });
  await settles(page, () => (document.querySelector(".start-row .primary") ? "" : "there is no first screen"));
  await settles(page, () => (document.documentElement.dataset.up === "" ? "" : "the page doesn't come up"), undefined, 20);
  assert.equal(asked.filter((path) => path === "/").length, 2);
});

for (const odd of ["#_=_", "#/pay", "#1", "#%"]) {
  inBrowser(`an address that ends in ${odd} opens the page like any other`, async (open) => {
    const page = await open({ part: odd });
    await settles(page, () => (document.querySelector("#regulators") ? "" : "the rest of the page isn't there"), undefined, 8);
    await pause(200);
    assert.ok(await page.evaluate(() => /Send money by\s*talking/.test(document.querySelector("h1")?.textContent ?? "")));
  });
}

inBrowser("a link further down goes there also before that part is here, with the keyboard", async (open) => {
  let arrives = () => {};
  const page = await open({ hold: /assets\/Rest-/, until: new Promise((done) => (arrives = done)) });
  try {
    await settles(page, () => (document.documentElement.dataset.up === "" ? "" : "the page doesn't come up"));
    await page.click(".to-record");
  } finally {
    arrives();
  }
  await settles(page, () => {
    const top = document.querySelector("#record")?.getBoundingClientRect().top;
    return location.hash === "#record" && top !== undefined && Math.abs(top) < 120 ? "" : `at ${location.hash}, ${top}`;
  }, undefined, 8);
  await page.keyboard.press("Tab");
  assert.ok(await page.evaluate(() => document.activeElement!.getBoundingClientRect().top > -50), "the next stop of the keyboard is from there on");
});

inBrowser("a link from elsewhere to a part of the page goes there, and one press of Back leaves again", async (open) => {
  const page = await open({ part: "api/hours" });
  await page.evaluate(() => void setTimeout(() => (location.href = "/#regulators"))); // Or it can be gone before it has answered.
  await settles(page, () => {
    const top = document.querySelector("#regulators")?.getBoundingClientRect().top;
    return location.hash === "#regulators" && top !== undefined && Math.abs(top) < 120 ? "" : `at ${location.href}, ${top}`;
  }, undefined, 8);
  await page.evaluate(() => void setTimeout(() => history.back()));
  await settles(page, () => (location.pathname === "/api/hours" ? "" : `Back leads to ${location.href}`));
});

for (const [what, calls] of [["is on a call", true], ["has scrolled on", false]] as const) {
  inBrowser(`somebody who ${what} by then isn't pulled to the part of the page that the address names`, async (open) => {
    let arrives = () => {};
    const page = await open({ part: "#regulators", hold: /assets\/Rest-/, until: new Promise((done) => (arrives = done)) });
    try {
      if (calls) {
        await startCall(page);
        await says(page, part(0));
      } else {
        await settles(page, () => (document.documentElement.dataset.up === "" ? "" : "the page doesn't come up"));
        await page.evaluate(() => scrollTo({ top: 200, behavior: "instant" }));
      }
    } finally {
      arrives();
    }
    const at = await page.evaluate(() => scrollY);
    await settles(page, () => (document.querySelector("#regulators") ? "" : "the rest of the page isn't there"), undefined, 8);
    await pause(300);
    assert.equal(await page.evaluate(() => scrollY), at);
  });
}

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
