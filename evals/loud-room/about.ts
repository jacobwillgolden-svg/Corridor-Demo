/** What the page's speech network makes of each made-up scene, and how loud the clerk was: the input of the layer that teach.py teaches.
 *
 *     PART=1/4 node evals/loud-room/about.ts <folder of scenes> */
import { readdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { inputs, INPUTS } from "../../frontend/src/listen/closest.ts";
import { CHUNK, speech } from "../../frontend/src/listen/speech.ts";

const read = (path: string | URL) => {
  const bytes = readFileSync(path);
  return bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.length) as ArrayBuffer;
};
const folder = process.argv[2];
const [part, of] = (process.env.PART ?? "1/1").split("/").map(Number);
const weights = read(new URL("../../frontend/src/listen/speech.bin", import.meta.url));

for (const name of readdirSync(folder).filter((file) => file.endsWith(".pcm")).sort().filter((_, at) => at % of === part - 1)) {
  const sound = new Int16Array(read(join(folder, name)));
  const his = new Float32Array(read(join(folder, name.replace(".pcm", ".clerk"))));
  const net = speech(weights);
  const chunks = Math.floor(sound.length / CHUNK);
  const out = new Float32Array(chunks * INPUTS);
  let quiet = 0;
  let since = 0;
  for (let k = 0; k < chunks; k++) {
    const sure = net.hear(Float32Array.from(sound.subarray(k * CHUNK, (k + 1) * CHUNK), (one) => one / 32768));
    inputs(net.about, his[k], out.subarray(k * INPUTS, (k + 1) * INPUTS));
    // As worker.ts does: its memory starts afresh now and then, while nobody speaks.
    since += 1;
    quiet = sure < 0.1 ? quiet + 1 : 0;
    if (since > 62 && quiet > 5) {
      net.forget();
      since = 0;
    }
  }
  writeFileSync(join(folder, name.replace(".pcm", ".about")), Buffer.from(out.buffer));
}
