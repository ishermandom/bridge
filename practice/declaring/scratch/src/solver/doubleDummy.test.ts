// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

import { describe, expect, it } from "vitest";
import { Strain } from "../model/auction";
import { Deal, Seat, Suit } from "../model/cards";
import { DoubleDummySolver } from "./doubleDummy";

/** A holding from rank characters, such as `AKQ`. */
function holding(ranks: string): number {
  return [...ranks].reduce(
    (bits, character) => bits | (1 << "  23456789TJQKA".indexOf(character)),
    0,
  );
}

// Each hand holds one whole suit: North spades, East hearts, South diamonds,
// West clubs.
const ONE_SUIT_EACH: Deal = [0, 1, 2, 3].map((seat) =>
  [0, 1, 2, 3].map((suit) => (suit === seat ? holding("AKQJT98765432") : 0)),
) as unknown as Deal;

describe("DoubleDummySolver", () => {
  it("gives the side on lead all thirteen tricks when it holds a running suit", async () => {
    const solver = await DoubleDummySolver.create();

    const results = solver.solve({
      trump: Strain.NoTrump,
      leader: Seat.East,
      trickSoFar: [],
      hands: ONE_SUIT_EACH,
    });

    expect(results.length).toBe(13);
    expect(results.every((result) => result.tricks === 13)).toBe(true);
  });

  it("counts the trick in progress for the side to play", async () => {
    // Two cards each, notrump. West has led the ♣A, and North must follow
    // with nothing that can win, so West's side takes both tricks and North's
    // side none: North's count includes the current trick, scored zero.
    const solver = await DoubleDummySolver.create();
    const hands: Deal = [
      [holding("32"), 0, 0, 0],
      [0, holding("32"), 0, 0],
      [0, 0, holding("32"), 0],
      [0, 0, 0, holding("K")],
    ];

    const results = solver.solve({
      trump: Strain.NoTrump,
      leader: Seat.West,
      trickSoFar: [{ suit: Suit.Clubs, rank: 14 }],
      hands,
    });

    expect(results.map((result) => result.tricks)).toEqual([0, 0]);
  });

  it("fills a table whose rows are strains and columns declarers", async () => {
    const solver = await DoubleDummySolver.create();

    const table = solver.table(ONE_SUIT_EACH);

    expect(table[Strain.Spades]).toEqual([13, 0, 13, 0]);
    expect(table[Strain.NoTrump]).toEqual([0, 0, 0, 0]);
  });
});
