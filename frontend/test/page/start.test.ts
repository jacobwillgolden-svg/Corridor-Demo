// From frontend/: npm run test:page
import { inBrowser, part, says, settles, SIZES, startCall, type Size } from "./page.ts";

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
