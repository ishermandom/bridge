// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// Calls, auctions, and the contract an auction ends in.

import { Seat, areSameSide, isNorthSouth, leftOf } from "./cards";

/** A denomination, numbered as the solver numbers trumps (notrump last). */
export enum Strain {
  Spades = 0,
  Hearts = 1,
  Diamonds = 2,
  Clubs = 3,
  NoTrump = 4,
}

export enum Vulnerability {
  None = "None",
  NorthSouth = "NS",
  EastWest = "EW",
  Both = "Both",
}

export enum Doubling {
  Undoubled = "",
  Doubled = "X",
  Redoubled = "XX",
}

export type Call =
  | { readonly kind: "pass" }
  | { readonly kind: "double" }
  | { readonly kind: "redouble" }
  | { readonly kind: "bid"; readonly level: number; readonly strain: Strain };

/** One call as made at the table, with what the bidder says it shows. */
export interface AuctionCall {
  readonly seat: Seat;
  readonly call: Call;
  readonly explanation: string | undefined;
}

export interface Contract {
  readonly level: number;
  readonly strain: Strain;
  readonly doubling: Doubling;
  readonly declarer: Seat;
}

const STRAIN_LETTERS = ["S", "H", "D", "C", "N"] as const;
export const STRAIN_SYMBOLS = ["♠", "♥", "♦", "♣", "NT"] as const;

export function isVulnerable(vulnerability: Vulnerability, seat: Seat) {
  switch (vulnerability) {
    case Vulnerability.None:
      return false;
    case Vulnerability.Both:
      return true;
    case Vulnerability.NorthSouth:
      return isNorthSouth(seat);
    case Vulnerability.EastWest:
      return !isNorthSouth(seat);
  }
}

/** Parses the bidder's notation: `P`, `X`, `XX`, or `1C` through `7N`. */
export function parseCall(text: string): Call {
  if (text === "P") {
    return { kind: "pass" };
  }
  if (text === "X") {
    return { kind: "double" };
  }
  if (text === "XX") {
    return { kind: "redouble" };
  }
  const level = Number(text[0]);
  const strainIndex = STRAIN_LETTERS.indexOf(
    text[1] as (typeof STRAIN_LETTERS)[number],
  );
  if (text.length !== 2 || !(level >= 1 && level <= 7) || strainIndex < 0) {
    throw new Error(`Unrecognized call: ${JSON.stringify(text)}`);
  }
  return { kind: "bid", level, strain: strainIndex };
}

/** A call for display: `Pass`, `X`, `XX`, `3♠`, `1NT`. */
export function formatCall(call: Call): string {
  switch (call.kind) {
    case "pass":
      return "Pass";
    case "double":
      return "X";
    case "redouble":
      return "XX";
    case "bid":
      return `${call.level}${STRAIN_SYMBOLS[call.strain]}`;
  }
}

/**
 * The contract an auction ends in, or `undefined` when all four players pass.
 *
 * The declarer is whichever member of the declaring side first named the final
 * strain. Callers pass only a finished auction: one ending in three passes
 * after a bid, or four passes.
 */
export function finalContract(
  calls: readonly AuctionCall[],
): Contract | undefined {
  const lastBidIndex = calls.findLastIndex(
    (entry) => entry.call.kind === "bid",
  );
  if (lastBidIndex < 0) {
    return undefined;
  }
  const lastBid = calls[lastBidIndex];
  if (lastBid.call.kind !== "bid") {
    throw new Error("unreachable: findLastIndex matched a bid");
  }
  const { level, strain } = lastBid.call;

  let doubling = Doubling.Undoubled;
  for (const entry of calls.slice(lastBidIndex + 1)) {
    if (entry.call.kind === "double") {
      doubling = Doubling.Doubled;
    } else if (entry.call.kind === "redouble") {
      doubling = Doubling.Redoubled;
    }
  }

  const declarerEntry = calls.find(
    (entry) =>
      entry.call.kind === "bid" &&
      entry.call.strain === strain &&
      areSameSide(entry.seat, lastBid.seat),
  );
  if (declarerEntry === undefined) {
    throw new Error("unreachable: the last bid itself names the strain");
  }
  return { level, strain, doubling, declarer: declarerEntry.seat };
}

/** The opening leader: declarer's left-hand opponent. */
export function openingLeader(contract: Contract): Seat {
  return leftOf(contract.declarer);
}

/** A contract for display, such as `4♠X`. */
export function formatContract(contract: Contract): string {
  return `${contract.level}${STRAIN_SYMBOLS[contract.strain]}${contract.doubling}`;
}
