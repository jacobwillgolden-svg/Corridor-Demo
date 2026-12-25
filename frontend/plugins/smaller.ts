import { readdir, readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { promisify } from "node:util";
import { brotliCompress, constants, gzip } from "node:zlib";
import type { Plugin } from "vite";

const KINDS = /\.(html|js|css|json|svg|glb|bin|txt)$/; // Pictures and fonts are as small as they get.

/** Writes a .br and a .gz beside each file that gets smaller by it, as small as they go. The server only hands them out. */
export function smaller(): Plugin {
  let folder = "";
  return {
    name: "smaller",
    apply: "build",
    configResolved: (config) => void (folder = join(config.root, config.build.outDir)),
    writeBundle: {
      order: "post",
      sequential: true,
      async handler(options) {
        const out = options.dir ?? folder;
        const files = (await readdir(out, { recursive: true })).filter((name) => KINDS.test(name));
        await Promise.all(files.map(async (name) => {
          const file = join(out, name), whole = await readFile(file);
          const br = await promisify(brotliCompress)(whole, { params: { [constants.BROTLI_PARAM_QUALITY]: 11, [constants.BROTLI_PARAM_LGWIN]: 24, [constants.BROTLI_PARAM_SIZE_HINT]: whole.length } });
          const gz = await promisify(gzip)(whole, { level: 9 });
          if (br.length < whole.length) await writeFile(`${file}.br`, br);
          if (gz.length < whole.length) await writeFile(`${file}.gz`, gz);
        }));
      },
    },
  };
}
