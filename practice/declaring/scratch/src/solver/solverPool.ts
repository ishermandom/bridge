// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// A pool of solver workers, so the robots' many solves per decision run in
// parallel on the player's cores. Each worker holds its own single-threaded
// solver (see dds/build.sh for why the solver itself is single-threaded).

import { Deal } from "../model/cards";
import {
  CardResult,
  DoubleDummyTable,
  SolverPosition,
  SolverRequest,
  SolverResponse,
  Solver,
} from "./types";

interface PendingRequest {
  readonly resolve: (response: SolverResponse) => void;
  readonly reject: (error: Error) => void;
}

interface PooledWorker {
  readonly worker: Worker;
  readonly pending: Map<number, PendingRequest>;
}

/** Leave one core for the page itself; more than six rarely helps. */
function defaultWorkerCount(): number {
  const cores = navigator.hardwareConcurrency || 2;
  return Math.max(1, Math.min(6, cores - 1));
}

export class SolverPool implements Solver {
  private readonly workers: PooledWorker[];
  private nextId = 0;

  constructor(workerCount: number = defaultWorkerCount()) {
    this.workers = Array.from({ length: workerCount }, () => {
      const worker = new Worker(new URL("./solverWorker.ts", import.meta.url), {
        type: "module",
      });
      const pooled: PooledWorker = { worker, pending: new Map() };
      worker.onmessage = (event: MessageEvent<SolverResponse>) => {
        const response = event.data;
        const request = pooled.pending.get(response.id);
        pooled.pending.delete(response.id);
        if (request === undefined) {
          console.error("Solver answered an unknown request", response);
          return;
        }
        if (response.kind === "error") {
          request.reject(new Error(response.message));
        } else {
          request.resolve(response);
        }
      };
      worker.onerror = (event) => {
        const error = new Error(`Solver worker failed: ${event.message}`);
        for (const request of pooled.pending.values()) {
          request.reject(error);
        }
        pooled.pending.clear();
      };
      return pooled;
    });
  }

  get size(): number {
    return this.workers.length;
  }

  async solve(position: SolverPosition): Promise<CardResult[]> {
    const response = await this.send({
      id: this.nextId++,
      kind: "solve",
      position,
    });
    if (response.kind !== "solve") {
      throw new Error(`Expected a solve response, got ${response.kind}`);
    }
    return [...response.results];
  }

  async table(deal: Deal): Promise<DoubleDummyTable> {
    const response = await this.send({
      id: this.nextId++,
      kind: "table",
      deal,
    });
    if (response.kind !== "table") {
      throw new Error(`Expected a table response, got ${response.kind}`);
    }
    return response.table;
  }

  /** Solves many positions at once, spread across the workers. */
  solveAll(positions: readonly SolverPosition[]): Promise<CardResult[][]> {
    return Promise.all(positions.map((position) => this.solve(position)));
  }

  /** Sends to the worker with the fewest requests outstanding. */
  private send(request: SolverRequest): Promise<SolverResponse> {
    const target = this.workers.reduce((least, candidate) =>
      candidate.pending.size < least.pending.size ? candidate : least,
    );
    return new Promise((resolve, reject) => {
      target.pending.set(request.id, { resolve, reject });
      target.worker.postMessage(request);
    });
  }
}
