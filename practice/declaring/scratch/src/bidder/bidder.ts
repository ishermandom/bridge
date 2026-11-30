// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// The page's handle on the bidding robot, which runs in its own worker (see
// bidderWorker.ts). It speaks this app's types; the worker speaks JSON.

import { AuctionCall, Vulnerability, parseCall } from "../model/auction";
import {
  Deal,
  SEATS,
  SUITS,
  Seat,
  handToPbn,
  seatFromLetter,
  seatLetter,
  suitLetter,
} from "../model/cards";
import type { BidderWorkerRequest, BidderWorkerResponse } from "./bidderWorker";
import { HonorRequirement, Range, SeatKnowledge } from "./types";

export interface BiddingResult {
  readonly calls: readonly AuctionCall[];
  /** What the auction showed about each seat, indexed by seat. */
  readonly knowledge: readonly SeatKnowledge[];
}

/** The JSON `browser_entry.bid_deal` answers with. */
interface BidDealResponse {
  calls: {
    seat: string;
    call: string;
    rule: string | null;
    explanation: string | null;
  }[];
  knowledge: Record<
    string,
    {
      hcp: [number, number];
      lengths: Record<string, [number, number]>;
      honors: Record<string, string | null>;
      balanced: boolean;
    }
  >;
}

export class Bidder {
  private readonly worker: Worker;
  private readonly ready: Promise<void>;
  private readonly pending = new Map<
    number,
    { resolve: (json: string) => void; reject: (error: Error) => void }
  >();
  private nextId = 0;

  constructor() {
    this.worker = new Worker(new URL("./bidderWorker.ts", import.meta.url), {
      type: "module",
    });
    this.ready = new Promise((resolve, reject) => {
      this.worker.onmessage = (event: MessageEvent<BidderWorkerResponse>) => {
        const message = event.data;
        if (message.kind === "ready") {
          resolve();
          return;
        }
        if (message.kind === "error" && message.id === -1) {
          reject(new Error(message.message));
          return;
        }
        const request = this.pending.get(message.id);
        this.pending.delete(message.id);
        if (request === undefined) {
          console.error("Bidder answered an unknown request", message);
        } else if (message.kind === "error") {
          request.reject(new Error(message.message));
        } else {
          request.resolve(message.response);
        }
      };
    });
    const pyodideUrl = new URL("pyodide/", document.baseURI).href;
    this.post({ kind: "init", pyodideUrl });
  }

  /** Resolves once Python and the bidder have loaded. */
  whenReady(): Promise<void> {
    return this.ready;
  }

  async bid(
    deal: Deal,
    dealer: Seat,
    vulnerability: Vulnerability,
  ): Promise<BiddingResult> {
    await this.ready;
    const request = JSON.stringify({
      dealer: seatLetter(dealer),
      vulnerability,
      hands: Object.fromEntries(
        SEATS.map((seat) => [seatLetter(seat), handToPbn(deal[seat])]),
      ),
    });
    const id = this.nextId++;
    const json = await new Promise<string>((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.post({ kind: "bid", id, request });
    });
    return parseBidDealResponse(json);
  }

  private post(message: BidderWorkerRequest): void {
    this.worker.postMessage(message);
  }
}

/**
 * The calls and knowledge in a reply from `browser_entry.bid_deal`, whose
 * docstring shows the reply's shape.
 */
export function parseBidDealResponse(json: string): BiddingResult {
  const response = JSON.parse(json) as BidDealResponse;
  const calls = response.calls.map((entry) => ({
    seat: seatFromLetter(entry.seat),
    call: parseCall(entry.call),
    explanation: entry.explanation ?? entry.rule ?? undefined,
  }));
  const knowledge = SEATS.map((seat) => {
    const seatKnowledge = response.knowledge[seatLetter(seat)];
    if (seatKnowledge === undefined) {
      throw new Error(
        `Bidder gave no knowledge for ${seatLetter(seat)}: ` +
          JSON.stringify(response.knowledge),
      );
    }
    const lengths: Range[] = SUITS.map(
      (suit) => seatKnowledge.lengths[suitLetter(suit)],
    );
    const honors = SUITS.map((suit) =>
      parseHonorRequirement(seatKnowledge.honors[suitLetter(suit)]),
    );
    return {
      highCardPoints: seatKnowledge.hcp,
      lengths,
      honors,
      isBalanced: seatKnowledge.balanced,
    };
  });
  return { calls, knowledge };
}

/** The honor requirement the bidder names, where `null` means none. */
function parseHonorRequirement(
  name: string | null | undefined,
): HonorRequirement {
  if (name === null) {
    return HonorRequirement.None;
  }
  const requirement = Object.values(HonorRequirement).find(
    (value) => value === name && value !== HonorRequirement.None,
  );
  if (requirement === undefined) {
    throw new Error(`Bidder named an unknown honor requirement: ${name}`);
  }
  return requirement;
}
