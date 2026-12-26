// From frontend/: npm run test:page
import assert from "node:assert/strict";
import { inBrowser, part, pause, says, settles, startCall, type Page } from "./page.ts";

const desk = <A>(page: Page, act: (desk: any, given: A) => void, given?: A) =>
  page.evaluate(([act, given]) => new Function("desk", "given", `(${act})(desk, given)`)((window as any).desk, given), [String(act), given] as const);
const reads = (page: Page, words: string) => settles(page, (words) => (document.querySelector(".notice")?.textContent?.includes(words) ? "" : `not to be read: ${words}`), words, 6);
const typed = async (page: Page, text: string) => {
  await page.fill("#caller-text", text);
  await page.keyboard.press("Enter");
};
const yeses = (page: Page) => page.evaluate(() => (window as any).desk.sent.filter((one: any) => one.text === "Yes, send it.").length);

inBrowser("a gap in the line is told in a few words, and the call goes on by itself from where it was", async (open) => {
  const page = await open();
  await startCall(page);
  for (const n of [0, 1, 2]) await says(page, part(n));
  await settles(page, () => (/Shall I send it/.test(document.querySelector(".caption-text")?.textContent ?? "") ? "" : "there is no read-back"));
  await desk(page, (desk) => desk.breaks());
  await reads(page, "he can't be reached just now");
  await reads(page, "The call goes on by itself, from where it was.");
  await typed(page, "Yes, send it.");
  await pause(500);
  assert.equal(await yeses(page), 0, "it waits on the phone");
  await desk(page, (desk) => (desk.network = true));
  await settles(page, () => (document.querySelector(".notice") ? "it still says that he can't be reached" : ""), undefined, 8);
  assert.equal(await yeses(page), 1, "and is sent once");
  await says(page, part(3));
  await settles(page, () => (/is sent/.test(document.querySelector(".caption-text")?.textContent ?? "") ? "" : "his answer isn't there"));
  assert.ok(await page.evaluate(() => !!document.querySelector(".end")), "the call is still on");
});

for (const [where, parts, words] of [
  ["before there was anything to send", [0, 1], "Nothing was sent after that."],
  ["while a yes could be on its way", [0, 1, 2], "it may have been sent"],
  ["after he had sent it", [0, 1, 2, 3], "Nothing was sent after that."],
] as const) {
  inBrowser(`a line that drops for good is honest about the money, ${where}`, async (open) => {
    const page = await open();
    await startCall(page);
    for (const n of parts) await says(page, part(n));
    await desk(page, (desk) => {
      desk.knows = false;
      desk.breaks();
      desk.network = true;
    });
    await settles(page, () => (document.querySelector(".start-row .primary") ? "" : "the call isn't over"), undefined, 6);
    await reads(page, words);
  });
}

const over = (page: Page) => settles(page, () => (document.querySelector(".start-row .primary") ? "" : "the call isn't over"), undefined, 6);
const moved = (page: Page, words: string) =>
  settles(page, (words) => {
    const tally = [...document.querySelectorAll(".ledger-tally div")].find((one) => /Money moved/.test(one.textContent ?? ""));
    return tally?.querySelector("dd")?.textContent === words ? "" : `the record says "Money moved: ${tally?.querySelector("dd")?.textContent}"`;
  }, words, 6);

inBrowser("what was sent while the line was gone is told, when the news of it comes with the end of the call", async (open) => {
  const page = await open();
  await startCall(page);
  for (const n of [0, 1, 2]) await says(page, part(n));
  await typed(page, "Yes, send it.");
  await says(page, part(3).filter(({ type }) => type === "tool"));
  await pause(1500); // He hasn't said it yet, however long that takes on a weak line.
  await says(page, [{ type: "ended", why: "line" }]);
  await over(page);
  await reads(page, "It was sent, and then the line dropped.");
  await moved(page, "Yes, simulated");
});

inBrowser("somebody who says yes and hangs up before the answer isn't told that nothing moved", async (open) => {
  const page = await open();
  for (const yes of [true, false]) {
    await startCall(page);
    for (const n of [0, 1, 2]) await says(page, part(n));
    if (yes) await typed(page, "Yes, send it.");
    await pause(300);
    await page.click(".end");
    await over(page);
    if (yes) await reads(page, "it may have been sent");
    else assert.equal(await page.evaluate(() => document.querySelector(".notice")?.textContent), undefined);
    await moved(page, yes ? "Not known" : "No");
    await pause(600); // Sooner, it would be the second half of a double tap.
  }
});

inBrowser("and somebody who hasn't said yes to him before hanging up is told nothing of the kind", async (open) => {
  const page = await open();
  for (const text of ["No, don't send it.", "What's the fee?", "Yes, send it."]) {
    await startCall(page);
    for (const n of [0, 1, 2]) await says(page, part(n));
    if (/Yes/.test(text)) await says(page, [{ type: "agent", text: "Please confirm." }, { type: "state", state: "speaking" }]);
    if (/Yes/.test(text)) await desk(page, (desk) => desk.speaks(5)); // It waits on the page until he has finished.
    await typed(page, text);
    await pause(300);
    assert.equal(await yeses(page), 0);
    await page.click(".end");
    await over(page);
    assert.equal(await page.evaluate(() => document.querySelector(".notice")?.textContent), undefined, text);
    await moved(page, "No");
    await pause(600);
  }
});

inBrowser("a yes that was spoken counts by what has left the page, and a mere noise doesn't", async (open) => {
  const page = await open({ lose: /speech-/, never: true }); // With it, the hum that stands in for the caller is no voice.
  for (const answered of [false, true]) {
    await startCall(page);
    for (const n of [0, 1, 2]) await says(page, part(n));
    await settles(page, () => ((window as any).desk.sent.at(-1)?.type === "played" ? "" : "he hasn't finished"));
    await pause(700);
    await desk(page, (desk) => desk.talks(true));
    await pause(900);
    await desk(page, (desk) => desk.talks(false));
    await settles(page, () => ((window as any).desk.sent.at(-1)?.type === "speech_end" ? "" : "nothing was heard"), undefined, 5);
    if (answered) await says(page, [{ type: "state", state: "hearing" }, { type: "state", state: "thinking" }, { type: "state", state: "listening" }]); // There were no words in it.
    await pause(200);
    await page.click(".end");
    await over(page);
    await moved(page, answered ? "No" : "Not known");
    if (!answered) await reads(page, "it may have been sent");
    await pause(600);
  }
});

inBrowser("a transfer that was sent before, and is named again, doesn't put \"Sent\" on the one that waits", async (open) => {
  const page = await open();
  await startCall(page);
  for (const n of [0, 1, 2, 3, 2]) await says(page, part(n));
  const word = () => (/Say yes/.test(document.querySelector(".quote")?.textContent ?? "") ? "" : `the card says "${document.querySelector(".quote")?.textContent}"`);
  await settles(page, word);
  const again = part(3).find(({ type }) => type === "tool")! as { result: object };
  await says(page, [{ ...again, result: { ...again.result, idempotent: true } }]);
  await pause(300);
  await settles(page, word);
});

inBrowser("a microphone that has stopped can still be turned on again after a gap in the line", async (open) => {
  const page = await open();
  await startCall(page);
  await says(page, part(0));
  await settles(page, () => ((window as any).desk.unplugs ? "" : "the microphone isn't open"));
  await pause(500);
  await desk(page, (desk) => desk.unplugs());
  await reads(page, "Your microphone stopped.");
  await desk(page, (desk) => desk.breaks());
  await reads(page, "he can't be reached just now");
  await desk(page, (desk) => (desk.network = true));
  await reads(page, "Your microphone stopped.");
  assert.ok(await page.evaluate(() => !!document.querySelector(".notice button")), "with its button");
  await says(page, [{ type: "agent", text: "Please confirm." }, { type: "state", state: "speaking" }]);
  await desk(page, (desk) => desk.speaks(2));
  await typed(page, "Yes, send it.");
  await reads(page, "He'll take your yes when he has read it all out.");
  await says(page, [{ type: "turn" }]);
  await reads(page, "Your microphone stopped.");
});

inBrowser("a line too weak for sound says so, and typing goes on", async (open) => {
  const page = await open({ line: { effectiveType: "3g" } });
  await startCall(page);
  await says(page, [{ type: "small" }, ...part(0)]);
  assert.ok(await page.evaluate(() => (window as any).desk.sent.some((one: any) => one.type === "small")), "the sound is small on a weak line");
  await says(page, [{ type: "mic", closed: "line", opens: "" }]);
  await reads(page, "Your connection is too weak for sound.");
  await reads(page, "type your lines");
  await typed(page, "My customer ID is CUST-1001.");
  assert.ok(await page.evaluate(() => (window as any).desk.sent.some((one: any) => one.text === "My customer ID is CUST-1001.")));
});

for (const [why, message] of Object.entries({ "the sound is given up": { type: "mic", closed: "line", opens: "" }, "a script takes over": { type: "mode", mode: "backup" } })) {
  inBrowser(`he goes on with his line when the microphone closes while somebody speaks over him: ${why}`, async (open) => {
    const page = await open({ lose: /speech-/, never: true }); // With it, the hum that stands in for the caller is no voice.
    await startCall(page);
    await says(page, part(0));
    await settles(page, () => ((window as any).desk.sent.some((one: any) => one.type === "played") ? "" : "his greeting isn't over"));
    await pause(500); // The microphone is open by now.
    await says(page, [{ type: "agent", text: "Shall I send it?" }, { type: "state", state: "speaking" }]);
    await desk(page, (desk) => desk.speaks(2));
    await says(page, [{ type: "turn" }]);
    await desk(page, (desk) => desk.talks(true));
    await settles(page, () => ((window as any).desk.sounds ? "" : "the caller isn't heard over him"));
    await says(page, [message]);
    await settles(page, () => ((window as any).desk.sent.filter((one: any) => one.type === "played").length === 2 ? "" : "he never comes to the end of his line"), undefined, 5);
  });
}
