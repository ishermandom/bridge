// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// A Web Worker running the bidding robot: SAYC Bridge's knowledge-based
// bidder, a Python program, inside Pyodide (Python compiled to WebAssembly).
//
// The Python sources are bundled into this worker as text and written into
// Pyodide's in-memory filesystem at startup. Requests and answers cross into
// Python as JSON strings, matching `browser_entry.bid_deal`.

import type { PyodideAPI } from "pyodide";

/** The vendored bidder's sources, keyed by path, bundled as raw text. */
const PYTHON_SOURCES = import.meta.glob(
  [
    "../../third_party/saycbridge/src/**/*.py",
    "!**/tests/**",
    "!**/*_unittest.py",
  ],
  { query: "?raw", import: "default", eager: true },
) as Record<string, string>;

const SOURCE_PREFIX = "../../third_party/saycbridge/src/";
const PYTHON_ROOT = "/bidder";

export type BidderWorkerRequest =
  | { readonly kind: "init"; readonly pyodideUrl: string }
  | { readonly kind: "bid"; readonly id: number; readonly request: string };

export type BidderWorkerResponse =
  | { readonly kind: "ready" }
  | { readonly kind: "bid"; readonly id: number; readonly response: string }
  | { readonly kind: "error"; readonly id: number; readonly message: string };

let bidDeal: ((requestJson: string) => string) | undefined;
let initialization: Promise<void> | undefined;

async function initialize(pyodideUrl: string): Promise<void> {
  // Loaded from the site's own copy of Pyodide (see scripts/copy-pyodide.mjs)
  // rather than bundled, so Pyodide finds its runtime files beside it.
  const { loadPyodide } = (await import(
    /* @vite-ignore */ `${pyodideUrl}pyodide.mjs`
  )) as { loadPyodide: (options: object) => Promise<PyodideAPI> };
  const pyodide = await loadPyodide({ indexURL: pyodideUrl });

  for (const [path, source] of Object.entries(PYTHON_SOURCES)) {
    const relativePath = path.slice(SOURCE_PREFIX.length);
    const target = `${PYTHON_ROOT}/${relativePath}`;
    pyodide.FS.mkdirTree(target.slice(0, target.lastIndexOf("/")));
    pyodide.FS.writeFile(target, source);
  }
  // The bidder logs a warning for every position its rules don't cover; in
  // the page those would only clutter the console.
  pyodide.runPython(
    [
      "import logging, sys",
      "logging.disable(logging.WARNING)",
      `sys.path.insert(0, ${JSON.stringify(PYTHON_ROOT)})`,
    ].join("\n"),
  );
  const entry = pyodide.pyimport("browser_entry");
  bidDeal = (requestJson: string) => entry.bid_deal(requestJson) as string;
}

self.onmessage = async (event: MessageEvent<BidderWorkerRequest>) => {
  const message = event.data;
  if (message.kind === "init") {
    initialization ??= initialize(message.pyodideUrl);
    try {
      await initialization;
      self.postMessage({ kind: "ready" } satisfies BidderWorkerResponse);
    } catch (error) {
      self.postMessage({
        kind: "error",
        id: -1,
        message: `Bidder failed to start: ${String(error)}`,
      } satisfies BidderWorkerResponse);
    }
    return;
  }

  try {
    await initialization;
    if (bidDeal === undefined) {
      throw new Error("Bidder asked to bid before it started");
    }
    const response = bidDeal(message.request);
    self.postMessage({
      kind: "bid",
      id: message.id,
      response,
    } satisfies BidderWorkerResponse);
  } catch (error) {
    self.postMessage({
      kind: "error",
      id: message.id,
      message: `Bidder failed on ${message.request}: ${String(error)}`,
    } satisfies BidderWorkerResponse);
  }
};
