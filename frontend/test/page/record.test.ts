// From frontend/: npm run test:page
import assert from "node:assert/strict";
import { inBrowser, says, settles, startCall, type Size } from "./page.ts";

type Desk = { sent: Record<string, unknown>[]; speaks: (seconds: number) => void };
const sent = (type: string) => ((window as unknown as { desk: Desk }).desk.sent.some((message) => message.type === type) ? "" : `no "${type}" yet`);

for (const size of ["small phone", "laptop"] as Size[]) {
  inBrowser(`after a call one tap shows how his voice came through, ${size}`, async (open) => {
    const page = await open({ size });
    await startCall(page);
    await says(page, [{ type: "agent", text: "Payments desk. My ID is no secret." }, { type: "state", state: "speaking" }]);
    await page.evaluate(() => (window as unknown as { desk: Desk }).desk.speaks(1));
    await says(page, [{ type: "turn", turn: 1 }]);
    await settles(page, sent, "played");
    const line = await page.evaluate(() => (window as unknown as { desk: Desk }).desk.sent.find((message) => message.type === "record"));
    assert.equal(line?.end, "all");
    assert.equal(line?.heard, 1);
    assert.ok(!/desk|secret/i.test(JSON.stringify(line)), "no word of the call");
    await page.click(".end");
    await settles(page, () => (document.querySelector(".his-voice summary")?.textContent?.includes("1 of 1 whole") ? "" : "no record on the page"));
    await page.click(".his-voice summary");
    await settles(page, () => {
      const said = document.querySelector(".his-voice li")?.textContent ?? "";
      const box = document.querySelector(".his-voice")!.getBoundingClientRect();
      return said.startsWith("All 1.0 s heard.") && box.left >= 0 && box.right <= innerWidth ? "" : `${said} ${box.left} ${box.right}`;
    });
  });
}
