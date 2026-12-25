// From frontend/: npm run test:page
import assert from "node:assert/strict";
import { inBrowser, part, says, settles, startCall } from "./page.ts";

inBrowser("a line that is typed is sent, and after hanging up he can be called again", async (open) => {
  const page = await open();
  for (let call = 0; call < 2; call++) {
    await startCall(page);
    await says(page, part(0));
    await page.fill("#caller-text", "What's my balance?");
    await page.keyboard.press("Enter");
    await settles(page, () => ((window as any).desk.sent.at(-1).text === "What's my balance?" ? "" : "the line wasn't sent"));
    assert.equal(await page.evaluate(() => (document.querySelector("#caller-text") as HTMLInputElement).value), "");
    await page.click(".end");
    await settles(page, () => ((window as any).desk.sent.at(-1).type === "hangup" ? "" : "he wasn't told that the call is over"));
  }
});
