// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// Copies Pyodide's runtime files from node_modules into public/pyodide/, so
// the site serves its own copy of Python instead of depending on a CDN at
// play time. The bidder needs only the core runtime and standard library, so
// none of Pyodide's optional package wheels are copied.

import { copyFileSync, existsSync, mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const scratchDir = dirname(dirname(fileURLToPath(import.meta.url)));
const sourceDir = join(scratchDir, "node_modules", "pyodide");
const targetDir = join(scratchDir, "public", "pyodide");

const runtimeFiles = [
  "pyodide.asm.mjs",
  "pyodide.asm.wasm",
  "pyodide.mjs",
  "pyodide-lock.json",
  "python_stdlib.zip",
];

mkdirSync(targetDir, { recursive: true });
for (const file of runtimeFiles) {
  const source = join(sourceDir, file);
  if (!existsSync(source)) {
    throw new Error(`copy-pyodide: missing ${source}; run npm install first`);
  }
  copyFileSync(source, join(targetDir, file));
}
console.log(
  `copy-pyodide: copied ${runtimeFiles.length} files to ${targetDir}`,
);
