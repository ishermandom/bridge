// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

import { beforeAll, describe, expect, it } from "vitest";
import { Doubling, Strain } from "../model/auction";
import { Deal, Hand, Seat, Suit } from "../model/cards";
import { Play, declarerTricks, withCardPlayed } from "../model/play";
import { DoubleDummySolver } from "../solver/doubleDummy";
import { Solver } from "../solver/types";
import { playOutDoubleDummy } from "./analysis";

/** A hand from PBN-style text, spades first: `AKQJ.AKQ.AKQ.987`. */
function hand(text: string): Hand {
  return text
    .split(".")
    .map((ranks) =>
      [...ranks].reduce(
        (bits, character) => bits | (1 << "  23456789TJQKA".indexOf(character)),
        0,
      ),
    ) as unknown as Hand;
}

/** 3NT by South with West on lead, from the opening lead. */
function makePlay(deal: Deal): Play {
  return {
    deal,
    contract: {
      level: 3,
      strain: Strain.NoTrump,
      doubling: Doubling.Undoubled,
      declarer: Seat.South,
    },
    plays: [],
  };
}

/** One in-process solver behind the same interface the worker pool offers. */
let solver: Solver;
beforeAll(async () => {
  const doubleDummy = await DoubleDummySolver.create();
  solver = {
    solve: async (position) => doubleDummy.solve(position),
    solveAll: async (positions) => positions.map((p) => doubleDummy.solve(p)),
    table: async (deal) => doubleDummy.table(deal),
  };
});

describe("playOutDoubleDummy", () => {
  // West can cash five clubs at once; North-South hold the other eight tricks.
  const clubRunDeal: Deal = [
    hand("AKQJ.AKQ.AKQ.987"),
    hand("7654.8765.8765.2"),
    hand("T98.JT9.JT9.6543"),
    hand("32.432.432.AKQJT"),
  ];

  it("plays all 52 cards, giving declarer the double-dummy tricks", async () => {
    const line = await playOutDoubleDummy(makePlay(clubRunDeal), solver);

    expect(line.plays).toHaveLength(52);
    expect(declarerTricks(line)).toBe(8);
  });

  it("goes on from a costly card, giving declarer what it let through", async () => {
    // A spade lead lets North-South cash ten tricks before the clubs run.
    const afterSpadeLead = withCardPlayed(makePlay(clubRunDeal), {
      suit: Suit.Spades,
      rank: 3,
    });

    const line = await playOutDoubleDummy(afterSpadeLead, solver);

    expect(declarerTricks(line)).toBe(10);
  });
});
