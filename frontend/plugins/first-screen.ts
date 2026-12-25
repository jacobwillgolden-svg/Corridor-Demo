import { runnerImport, type Plugin, type Rolldown } from "vite";

/** Puts the first screen into index.html: its words, its rules and the few lines of script that answer a tap. A phone on a weak
 *  connection can draw it from the first bytes, without asking for another file. The server lets the script in by its hash. */
export function firstScreen(): Plugin {
  return {
    name: "first-screen",
    apply: "build",
    enforce: "post",
    config: () => ({
      build: {
        modulePreload: { polyfill: false }, // It would stand in the page as well.
        rolldownOptions: {
          input: { index: "index.html", early: "src/early.ts", page: "src/main.tsx" },
          preserveEntrySignatures: "exports-only", // src/first.ts fetches the other two by name.
        },
      },
    }),
    transformIndexHtml: {
      order: "post",
      async handler(html, { bundle }) {
        if (!bundle) return;
        const chunks = Object.values(bundle).filter((one): one is Rolldown.OutputChunk => one.type === "chunk");
        const entry = (name: string) => {
          const found = chunks.find((one) => one.isEntry && one.name === name);
          if (!found) throw new Error(`no ${name} in the build`);
          return found;
        };
        /** What a file needs, before the file itself. */
        const with_all = (chunk: Rolldown.OutputChunk, seen = new Set<string>()): Set<string> => {
          for (const name of chunk.imports) if (!seen.has(name)) with_all(bundle[name] as Rolldown.OutputChunk, seen);
          return seen.add(chunk.fileName);
        };
        const call = [...with_all(entry("early"))], page = [...with_all(entry("page"))];
        const rules = page.flatMap((name) => [...((bundle[name] as Rolldown.OutputChunk).viteMetadata?.importedCss ?? [])]);
        const paths = (names: string[]) => names.map((name) => `/${name}`);

        const first = entry("index");
        if (first.imports.length) throw new Error(`the first lines of script wait for ${first.imports}`);
        const code = first.code
          .replace(/\bFILES\b/g, () => `(${JSON.stringify({ call: paths(call), page: paths(page.filter((name) => !call.includes(name))), rules: paths(rules) })})`)
          .replaceAll("</script", "<\\/script").trim();
        delete bundle[first.fileName];

        const { module } = await runnerImport<typeof import("../src/prerender")>("/src/prerender.tsx", { configFile: false, logLevel: "error" });
        return html
          .replace(/<link rel="stylesheet"[^>]*href="\/([^"]+)"[^>]*>/, (_, name: string) => {
            const { source } = bundle[name] as Rolldown.OutputAsset;
            delete bundle[name];
            return `<style>${String(source).trim()}</style>`;
          })
          .replace(/\s*<script type="module"[^>]*><\/script>/, "")
          .replace('<div id="root"></div>', () => `<div id="root">${module.startPage()}</div>`)
          .replace("</body>", () => `<script type="module">${code}</script>\n  </body>`);
      },
    },
  };
}
