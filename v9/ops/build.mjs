import { build } from "esbuild";
import { copyFile, mkdir } from "node:fs/promises";
const dest = "static/build";
await mkdir(dest, { recursive: true });
for (const [source, name] of [
  ["@fontsource-variable/dm-sans", "dm-sans-latin-wght-normal"],
  ["@fontsource-variable/manrope", "manrope-latin-wght-normal"],
  ["@fontsource-variable/fraunces", "fraunces-latin-wght-italic"],
  ["@fontsource/ibm-plex-mono", "ibm-plex-mono-latin-500-normal"],
]) {
  await copyFile(
    "node_modules/" + source + "/files/" + name + ".woff2",
    dest + "/" + name + ".woff2",
  );
  await copyFile(
    "node_modules/" + source + "/LICENSE",
    dest + "/" + name + ".txt",
  );
}
await build({
  entryPoints: ["assets/site.ts", { in: "assets/entry.css", out: "site" }],
  bundle: true,
  outdir: dest,
  minify: true,
  target: "es2020",
  external: ["*.woff2", "/static/*"],
});
