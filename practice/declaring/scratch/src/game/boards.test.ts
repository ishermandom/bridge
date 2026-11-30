// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

import { describe, expect, it } from "vitest";
import { NO_KNOWLEDGE } from "../bidder/types";
import { Doubling, Strain, Vulnerability, parseCall } from "../model/auction";
import { Deal, Seat } from "../model/cards";
import { Board, rotatedToSouth } from "./boards";

/** Hands told apart by a single marker card each, enough to track seats. */
const MARKED_DEAL: Deal = [
  [1 << 14, 0, 0, 0],
  [0, 1 << 14, 0, 0],
  [0, 0, 1 << 14, 0],
  [0, 0, 0, 1 << 14],
];

function makeBoard(declarer: Seat, vulnerability: Vulnerability): Board {
  return {
    id: "test",
    deal: MARKED_DEAL,
    dealer: Seat.North,
    vulnerability,
    auction: [
      { seat: Seat.North, call: parseCall("1N"), explanation: undefined },
    ],
    contract: {
      level: 1,
      strain: Strain.NoTrump,
      doubling: Doubling.Undoubled,
      declarer,
    },
    knowledge: [NO_KNOWLEDGE, NO_KNOWLEDGE, NO_KNOWLEDGE, NO_KNOWLEDGE],
  };
}

describe("rotatedToSouth", () => {
  it("moves an East declarer's hand, the dealer, and the calls together", () => {
    const rotated = rotatedToSouth(makeBoard(Seat.East, Vulnerability.None));

    // Every seat turns one place clockwise: East's marker (the heart ace) now
    // sits South, and North's (the spade ace) sits East.
    expect(rotated.contract.declarer).toBe(Seat.South);
    expect(rotated.deal[Seat.South]).toEqual([0, 1 << 14, 0, 0]);
    expect(rotated.deal[Seat.East]).toEqual([1 << 14, 0, 0, 0]);
    expect(rotated.dealer).toBe(Seat.East);
    expect(rotated.auction[0].seat).toBe(Seat.East);
  });

  it("swaps the sides' vulnerability on a quarter turn", () => {
    const rotated = rotatedToSouth(
      makeBoard(Seat.West, Vulnerability.NorthSouth),
    );

    expect(rotated.vulnerability).toBe(Vulnerability.EastWest);
  });

  it("keeps vulnerability on a half turn", () => {
    const rotated = rotatedToSouth(
      makeBoard(Seat.North, Vulnerability.NorthSouth),
    );

    expect(rotated.vulnerability).toBe(Vulnerability.NorthSouth);
  });
});
