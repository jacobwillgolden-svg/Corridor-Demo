// From frontend/: npm run test:page
import assert from "node:assert/strict";
import { asked, inBrowser, part, pause, says, settles, startCall, type Size } from "./page.ts";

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

type Desk = { sent: { type: string }[]; speaks: (seconds: number) => void };

for (const { where, line, every, come } of [
  { where: "a good line", line: {}, every: 800, come: true },
  { where: "a weak line that brings his voice fast", line: { effectiveType: "3g" }, every: 0, come: true },
  { where: "a weak line that brings it slowly", line: { effectiveType: "3g" }, every: 800, come: false },
  { where: "any line with the data saver on", line: { saveData: true }, every: 0, come: false },
]) {
  inBrowser(`what tells the caller from a loud room ${come ? "comes with his greeting" : "is left out"} on ${where}`, async (open) => {
    const page = await open({ line });
    const speaks = () => page.evaluate(() => (window as unknown as { desk: Desk }).desk.speaks(0.5)); // 24 kilobytes.
    await startCall(page);
    await says(page, [{ type: "agent", text: "Payments desk." }, { type: "state", state: "speaking" }]);
    await speaks();
    await pause(every);
    await speaks();
    assert.deepEqual(asked.filter((path) => /worker-|speech-|closest-/.test(path)), [], "nothing beside his voice while it is coming");
    await says(page, [{ type: "turn", n: 1 }, { type: "state", state: "listening" }]);
    await settles(page, () => ((window as unknown as { desk: Desk }).desk.sent.some(({ type }) => type === "played") ? "" : "his greeting isn't over"));
    await pause(500);
    assert.deepEqual(["worker-", "speech-", "closest-"].map((file) => asked.some((path) => path.includes(file))), [come, come, come]);
    await page.click(".end");
    await settles(page, (wanted) => {
      const told = document.querySelector(".his-voice")?.textContent ?? "no record";
      return told.includes(wanted) ? "" : told;
    }, `Listening networks: ${come ? "used after" : "no room on the line."}`);
  });
}
