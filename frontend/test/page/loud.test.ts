// From frontend/: npm run test:page
import assert from "node:assert/strict";
import { inBrowser, part, says, settles, startCall, type Size } from "./page.ts";

const notice = (wanted: string) => {
  const told = document.querySelector(".call-panel .notice")?.textContent ?? "";
  return (wanted ? told.includes(wanted) : !told) ? "" : `the notice is "${told}"`;
};

for (const size of ["phone", "small phone", "phone on its side", "laptop"] as Size[]) {
  inBrowser(`when he can't make it out, typing is one tap away and nothing leaves the screen, ${size}`, async (open) => {
    const page = await open({ size });
    await startCall(page);
    await says(page, [...part(0), ...part(1), ...part(2), { type: "lost", noisy: true }]);
    await settles(page, notice, "It's loud where you are");
    await settles(page, () =>
      [".captions", ".notice button", ".suggest button", "#caller-text", ".end"]
        .map((what) => ({ what, ...document.querySelector(`.call-panel ${what}`)!.getBoundingClientRect().toJSON() }))
        .filter(({ top, bottom }) => top < 0 || bottom > innerHeight + 1)
        .map(({ what, top, bottom }) => `${what} is at ${Math.round(top)} to ${Math.round(bottom)} of ${innerHeight}`)
        .join(", "),
    );
    await page.click(".call-panel .notice button");
    assert.equal(await page.evaluate(() => document.activeElement?.id), "caller-text", "a tap opens the keyboard");
    await says(page, [{ type: "you", text: "Yes, send it." }]);
    await settles(page, notice, "");
  });
}
