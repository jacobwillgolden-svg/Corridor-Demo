// From frontend/: npm run test:page
import assert from "node:assert/strict";
import { inBrowser, part, says, settles, startCall } from "./page.ts";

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
