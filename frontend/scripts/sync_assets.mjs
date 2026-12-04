// frontend/scripts/sync_assets.mjs - copies the built GLBs and recorded replays into public/ before dev/build.
// In: ../art/glb/proofstrike_{environment,agents,battlefield}.glb, ../fixtures/replay/*.json, ../fixtures/dev/*.json
// Out: public/glb/*.glb, public/replay/*.json + public/replay/index.json, public/dev/*.json + index.json
// The showcase GLB is copied for the idle attract view only: an illustrative base shown, and labelled as such, while no
// run is loaded. As soon as a run starts the battlefield is built only from Scout facts.
import { copyFileSync, mkdirSync, readdirSync, writeFileSync, existsSync, readFileSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const repo = join(here, "..", "..");
const pub = join(here, "..", "public");

mkdirSync(join(pub, "glb"), { recursive: true });
for (const n of ["environment", "agents", "battlefield", "showcase"]) {
  copyFileSync(join(repo, "art", "glb", `proofstrike_${n}.glb`), join(pub, "glb", `proofstrike_${n}.glb`));
}
for (const [src, dst] of [["replay", "replay"], ["dev", "dev"]]) {
  const dir = join(repo, "fixtures", src);
  mkdirSync(join(pub, dst), { recursive: true });
  const index = [];
  if (existsSync(dir)) {
    for (const f of readdirSync(dir).filter((x) => x.endsWith(".json")).sort()) {
      copyFileSync(join(dir, f), join(pub, dst, f));
      const j = JSON.parse(readFileSync(join(dir, f), "utf8"));
      index.push({ file: f, run_id: j.run_id ?? null, label: j.label ?? f, recorded_at: j.recorded_at ?? null });
    }
  }
  writeFileSync(join(pub, dst, "index.json"), JSON.stringify(index, null, 1));
}
console.log("assets synced");
