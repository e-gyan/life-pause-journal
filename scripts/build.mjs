import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import * as esbuild from "esbuild";

const root = process.cwd();

function runStep(label, command, args) {
  console.log(`[build] ${label}`);
  execFileSync(command, args, { stdio: "inherit", cwd: root });
}

// 1. Type-check neon.ts, Neon Functions, and browser Realtime client
const tscPath = path.join(root, "node_modules", "typescript", "bin", "tsc");
runStep("TypeScript check (neon.ts, functions/pulse.ts, src/realtime-client.ts)", process.execPath, [
  tscPath,
  "--noEmit",
]);

// 2. Bundle browser Neon Realtime client into static/js/neon-realtime.bundle.js
console.log("[build] Bundling Neon Realtime browser client -> static/js/neon-realtime.bundle.js");
await esbuild.build({
  entryPoints: [path.join(root, "src", "realtime-client.ts")],
  outfile: path.join(root, "static", "js", "neon-realtime.bundle.js"),
  bundle: true,
  format: "iife",
  platform: "browser",
  target: ["es2022"],
  minify: true,
  sourcemap: false,
});

// 3. Validate Neon Function compiles cleanly for Node 24
console.log("[build] Verifying Neon Function bundle (functions/pulse.ts)");
await esbuild.build({
  entryPoints: [path.join(root, "functions", "pulse.ts")],
  bundle: true,
  write: false,
  format: "esm",
  platform: "node",
  target: ["node24"],
});

// 3b. Copy self-hosted sql.js WASM assets for 100% offline browser SQLite reading
const vendorDir = path.join(root, "static", "js", "vendor");
fs.mkdirSync(vendorDir, { recursive: true });
for (const fname of ["sql-wasm.js", "sql-wasm.wasm"]) {
  const srcFile = path.join(root, "node_modules", "sql.js", "dist", fname);
  if (!fs.existsSync(srcFile)) {
    throw new Error(`Missing sql.js asset: ${srcFile}`);
  }
  fs.copyFileSync(srcFile, path.join(vendorDir, fname));
}
console.log("[build] Synced sql.js WASM assets -> static/js/vendor/");

// 4. Syntax-check frontend scripts
for (const rel of [
  "static/js/offline.js",
  "static/js/mysword-offline.js",
  "static/js/app.js",
  "static/js/neon-realtime.bundle.js",
]) {
  const full = path.join(root, rel);
  if (!fs.existsSync(full)) {
    throw new Error(`Expected asset missing: ${rel}`);
  }
  runStep(`Syntax check (${rel})`, process.execPath, ["--check", full]);
}

console.log("[build] All build checks passed.");
