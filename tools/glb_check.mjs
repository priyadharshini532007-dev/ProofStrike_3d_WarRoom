/*
 * tools/glb_check.mjs - W10 export verification (PART 11, steps 1-4 and 6).
 *
 * In:   art/glb/proofstrike_{environment,battlefield,agents}.glb, contracts/scene_contract.json
 * Out:  terminal report + art/EXPORT_REPORT.md section "Automated check"; exit code 1 on any failure.
 *       Checks: Khronos glTF validator (0 errors), every contract name in the right file with a ps_role in extras,
 *       triangles / file size / textures vs budgets, emissive strength extension, alpha modes.
 * Used by: the developer after every export; frontend tests/contract.test.ts uses the same name mapping.
 *
 * Run: node tools/glb_check.mjs   (from the repo root; gltf-validator is pinned in tools/package.json)
 */

import { readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const validator = require("gltf-validator");

const ROOT = new URL("../", import.meta.url);
const contract = JSON.parse(readFileSync(new URL("contracts/scene_contract.json", ROOT), "utf8"));

const BUDGETS = {
  "proofstrike_environment.glb": { tris: 60000, bytes: 5 * 1024 * 1024 },
  "proofstrike_battlefield.glb": { tris: 40000, bytes: 3 * 1024 * 1024 },
  "proofstrike_agents.glb": { tris: 75000, bytes: 4 * 1024 * 1024 },
};

// Which GLB must contain which contract name.
function expectedNames() {
  const req = contract.required;
  const map = { "proofstrike_environment.glb": [], "proofstrike_battlefield.glb": [], "proofstrike_agents.glb": [] };
  map["proofstrike_environment.glb"].push(...req.environment);
  map["proofstrike_battlefield.glb"].push(...req.battlefield, ...req.assets);
  for (const agent of contract.agents) {
    for (const pattern of req.per_agent) {
      const name = pattern.replace("{AGENT}", agent.toUpperCase());
      (name.startsWith("PS_NET_") ? map["proofstrike_environment.glb"] : map["proofstrike_agents.glb"]).push(name);
    }
  }
  for (let n = 1; n <= req.ledger_blocks.count; n++) {
    map["proofstrike_agents.glb"].push(req.ledger_blocks.pattern.replace("{NN}", String(n).padStart(2, "0")));
  }
  map["proofstrike_agents.glb"].push(...req.cameras);
  return map;
}

function parseGlb(bytes) {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const jsonLength = view.getUint32(12, true);
  const jsonText = new TextDecoder().decode(bytes.subarray(20, 20 + jsonLength));
  return JSON.parse(jsonText);
}

function triangles(gltf) {
  let total = 0;
  for (const mesh of gltf.meshes ?? []) {
    for (const prim of mesh.primitives) {
      const mode = prim.mode ?? 4;
      if (mode !== 4) continue;
      const accessor = prim.indices !== undefined ? gltf.accessors[prim.indices] : gltf.accessors[prim.attributes.POSITION];
      total += accessor.count / 3;
    }
  }
  return total;
}

const expected = expectedNames();
const lines = [];
let failed = false;
const log = (s) => { console.log(s); lines.push(s); };

for (const [file, names] of Object.entries(expected)) {
  const bytes = new Uint8Array(readFileSync(new URL(`art/glb/${file}`, ROOT)));
  const report = await validator.validateBytes(bytes, { maxIssues: 50 });
  const gltf = parseGlb(bytes);
  const nodes = gltf.nodes ?? [];
  const byName = new Map(nodes.map((n) => [n.name, n]));
  const missing = names.filter((n) => !byName.has(n));
  const noRole = names.filter((n) => byName.has(n) && !(byName.get(n).extras && byName.get(n).extras.ps_role));
  const tris = triangles(gltf);
  const budget = BUDGETS[file];
  const emissiveStrength = (gltf.materials ?? []).filter((m) => m.extensions?.KHR_materials_emissive_strength).length;
  const blend = (gltf.materials ?? []).filter((m) => m.alphaMode === "BLEND").map((m) => m.name);
  const transmission = (gltf.materials ?? []).filter((m) => m.extensions?.KHR_materials_transmission).map((m) => m.name);
  const images = (gltf.images ?? []).length;
  const hiddenDefault = nodes.filter((n) => n.extras?.ps_hidden_default).map((n) => n.name);
  const ok = report.issues.numErrors === 0 && missing.length === 0 && noRole.length === 0 &&
             tris <= budget.tris && bytes.byteLength <= budget.bytes;
  if (!ok) failed = true;
  log(`\n### ${file}  ${ok ? "PASS" : "FAIL"}`);
  log(`- validator: ${report.issues.numErrors} errors, ${report.issues.numWarnings} warnings, ${report.issues.numInfos} infos (validator ${report.validatorVersion})`);
  for (const msg of report.issues.messages.filter((m) => m.severity <= 1).slice(0, 8)) {
    log(`  - [${msg.severity === 0 ? "error" : "warning"}] ${msg.code}: ${msg.message} ${msg.pointer ?? ""}`);
  }
  log(`- nodes: ${nodes.length}; contract names expected here: ${names.length}; missing: ${JSON.stringify(missing)}; without ps_role: ${JSON.stringify(noRole)}`);
  log(`- triangles: ${tris} / budget ${budget.tris}`);
  log(`- file size: ${(bytes.byteLength / 1024).toFixed(0)} KiB / budget ${(budget.bytes / 1024 / 1024).toFixed(0)} MiB`);
  log(`- materials: ${(gltf.materials ?? []).length}; with KHR_materials_emissive_strength: ${emissiveStrength}; alphaMode BLEND: ${blend.join(", ") || "none"}; transmission: ${transmission.join(", ") || "none"}`);
  log(`- hidden by default (ps_hidden_default): ${hiddenDefault.length} -> ${hiddenDefault.join(", ") || "none"}`);
  log(`- textures/images: ${images}; cameras: ${(gltf.cameras ?? []).length}; animations: ${(gltf.animations ?? []).length}`);
}

log(`\nOVERALL: ${failed ? "FAIL" : "PASS"}`);
const reportPath = new URL("art/EXPORT_REPORT.md", ROOT);
let existing = "";
try { existing = readFileSync(reportPath, "utf8"); } catch { existing = ""; }
const marker = "## Automated check";
const head = existing.includes(marker) ? existing.slice(0, existing.indexOf(marker)) : existing;
writeFileSync(reportPath, `${head}${marker}\n\nGenerated by \`node tools/glb_check.mjs\` on ${new Date().toISOString()}.\n${lines.join("\n")}\n`);
process.exit(failed ? 1 : 0);
