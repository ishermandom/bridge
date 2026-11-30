// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// A Web Worker hosting one double-dummy solver. It answers requests in the
// order they arrive; `SolverPool` spreads requests across several of these.

import { DoubleDummySolver } from "./doubleDummy";
import { SolverRequest, SolverResponse } from "./types";

const solverReady = DoubleDummySolver.create();

self.onmessage = async (event: MessageEvent<SolverRequest>) => {
  const request = event.data;
  let response: SolverResponse;
  try {
    const solver = await solverReady;
    response =
      request.kind === "solve"
        ? {
            id: request.id,
            kind: "solve",
            results: solver.solve(request.position),
          }
        : { id: request.id, kind: "table", table: solver.table(request.deal) };
  } catch (error) {
    response = { id: request.id, kind: "error", message: String(error) };
  }
  self.postMessage(response);
};
