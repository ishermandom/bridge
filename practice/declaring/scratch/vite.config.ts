// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// Vite config: React via the official plugin; workers built as ES modules so
// they can import the solver's ES-module glue; and a relative base so the
// built site works from any subpath, such as a GitHub Pages project URL.

import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  base: "./",
  plugins: [react()],
  build: {
    // License texts stay separate files: browsers refuse to open a link to an
    // inlined `data:` URL.
    assetsInlineLimit: (filePath) =>
      filePath.includes("LICENSE") ? false : undefined,
  },
  worker: {
    format: "es",
  },
});
