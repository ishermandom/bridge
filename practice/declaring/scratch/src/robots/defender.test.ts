// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

import { beforeAll, describe, expect, it } from "vitest";
import { HonorRequirement, NO_KNOWLEDGE, SeatKnowledge } from "../bidder/types";
import { Doubling, Strain } from "../model/auction";
import {
  Card,
  Deal,
  Hand,
  Seat,
  Suit,
  ranksOf,
  suitLength,
} from "../model/cards";
import { Play, remainingHands, withCardPlayed } from "../model/play";
import { DoubleDummySolver } from "../solver/doubleDummy";
import { Solver } from "../solver/types";
import { chooseDefenderCard } from "./defender";
import { defenderView, sampleLayouts } from "./sampling";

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

function card(suit: Suit, rankCharacter: string): Card {
  return { suit, rank: "  23456789TJQKA".indexOf(rankCharacter) };
}

// West must cash five clubs at once against 3NT, or declarer takes ten.
const CLUB_RUN_DEAL: Deal = [
  hand("AKQJ.AKQ.AKQ.987"),
  hand("7654.8765.8765.2"),
  hand("T98.JT9.JT9.6543"),
  hand("32.432.432.AKQJT"),
];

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

/** A seeded random source, so a failing test fails the same way each run. */
function seededRandom(seed: number): () => number {
  let state = seed;
  return () => {
    state = (state * 1103515245 + 12345) % 2147483648;
    return state / 2147483648;
  };
}

const ALL_UNKNOWN = [NO_KNOWLEDGE, NO_KNOWLEDGE, NO_KNOWLEDGE, NO_KNOWLEDGE];

describe("chooseDefenderCard", () => {
  it("leads the top of a running sequence that beats the contract", async () => {
    const card = await chooseDefenderCard(
      makePlay(CLUB_RUN_DEAL),
      ALL_UNKNOWN,
      solver,
      seededRandom(1),
    );

    expect(card).toEqual({ suit: Suit.Clubs, rank: 14 });
  });

  it("follows with the lowest of cards that are all equal", async () => {
    let play = makePlay(CLUB_RUN_DEAL);
    play = withCardPlayed(play, card(Suit.Spades, "2")); // West
    play = withCardPlayed(play, card(Suit.Spades, "A")); // North

    // East's 7654 of spades touch one another: no one else holds a card
    // between them.
    const chosen = await chooseDefenderCard(
      play,
      ALL_UNKNOWN,
      solver,
      seededRandom(2),
    );

    expect(chosen).toEqual(card(Suit.Spades, "4"));
  });
});

describe("sampleLayouts", () => {
  /** Two club tricks to West, East showing out on the second. */
  function afterEastShowsOut(): Play {
    let play = makePlay(CLUB_RUN_DEAL);
    for (const [suit, rank] of [
      [Suit.Clubs, "A"], // West
      [Suit.Clubs, "7"], // North
      [Suit.Clubs, "2"], // East
      [Suit.Clubs, "3"], // South
      [Suit.Clubs, "K"], // West
      [Suit.Clubs, "8"], // North
      [Suit.Spades, "4"], // East shows out
      [Suit.Clubs, "4"], // South
    ] as const) {
      play = withCardPlayed(play, card(suit, rank));
    }
    return play;
  }

  it("leaves the visible hands exactly as they are", () => {
    const play = afterEastShowsOut();
    const actual = remainingHands(play);

    const layouts = sampleLayouts(
      defenderView(play, Seat.West, ALL_UNKNOWN),
      20,
      seededRandom(3),
    );

    expect(layouts.length).toBe(20);
    for (const layout of layouts) {
      expect(layout[Seat.West]).toEqual(actual[Seat.West]);
      expect(layout[Seat.North]).toEqual(actual[Seat.North]);
    }
  });

  it("gives every outstanding card of a suit to the hand that hasn't shown out", () => {
    const play = afterEastShowsOut();

    const layouts = sampleLayouts(
      defenderView(play, Seat.West, ALL_UNKNOWN),
      20,
      seededRandom(4),
    );

    // South's club 6 and 5 are the only clubs West can't see.
    for (const layout of layouts) {
      expect(layout[Seat.East][Suit.Clubs]).toBe(0);
      expect(layout[Seat.South][Suit.Clubs]).toBe(hand("...65")[Suit.Clubs]);
    }
  });

  it("varies how the other unseen cards are split", () => {
    const play = afterEastShowsOut();

    const layouts = sampleLayouts(
      defenderView(play, Seat.West, ALL_UNKNOWN),
      20,
      seededRandom(5),
    );

    const southSpades = new Set(layouts.map((layout) => layout[Seat.South][0]));
    expect(southSpades.size).toBeGreaterThan(1);
  });

  it("gives a seat the honors its bidding promised", () => {
    const southHasTopHearts: SeatKnowledge = {
      ...NO_KNOWLEDGE,
      honors: [
        HonorRequirement.None,
        HonorRequirement.TwoOfTopThree,
        HonorRequirement.None,
        HonorRequirement.None,
      ],
    };
    const knowledge = [
      NO_KNOWLEDGE,
      NO_KNOWLEDGE,
      southHasTopHearts,
      NO_KNOWLEDGE,
    ];

    const layouts = sampleLayouts(
      defenderView(makePlay(CLUB_RUN_DEAL), Seat.West, knowledge),
      20,
      seededRandom(6),
    );

    const aceKingQueen = hand(".AKQ..")[Suit.Hearts];
    for (const layout of layouts) {
      const southTopHearts = layout[Seat.South][Suit.Hearts] & aceKingQueen;
      expect(ranksOf(southTopHearts).length).toBeGreaterThanOrEqual(2);
    }
  });

  it("reads partner's high spot card on dummy's lead as an even count", () => {
    let play = makePlay(CLUB_RUN_DEAL);
    for (const [suit, rank] of [
      [Suit.Hearts, "2"], // West
      [Suit.Hearts, "A"], // North wins
      [Suit.Hearts, "5"], // East
      [Suit.Hearts, "9"], // South
      [Suit.Spades, "A"], // North leads
      [Suit.Spades, "7"], // East, high from 7654
    ] as const) {
      play = withCardPlayed(play, card(suit, rank));
    }

    const layouts = sampleLayouts(
      defenderView(play, Seat.West, ALL_UNKNOWN),
      20,
      seededRandom(8),
    );

    // The 7 is a high signal only when East holds a lower spot card too; West
    // holds the 3 and 2, so that means the 6, 5, or 4.
    const playedSeven = hand("7...")[Suit.Spades];
    const lowerSpots = hand("654...")[Suit.Spades];
    const highSignalLayouts = layouts.filter(
      (layout) => (layout[Seat.East][Suit.Spades] & lowerSpots) !== 0,
    );
    expect(highSignalLayouts.length).toBeGreaterThan(0);
    for (const layout of highSignalLayouts) {
      const eastSpades = layout[Seat.East][Suit.Spades] | playedSeven;
      expect(suitLength(eastSpades) % 2).toBe(0);
    }
  });

  it("gives a balanced seat at most one doubleton", () => {
    const southIsBalanced: SeatKnowledge = {
      ...NO_KNOWLEDGE,
      lengths: [
        [2, 5],
        [2, 5],
        [2, 5],
        [2, 5],
      ],
      isBalanced: true,
    };
    const knowledge = [
      NO_KNOWLEDGE,
      NO_KNOWLEDGE,
      southIsBalanced,
      NO_KNOWLEDGE,
    ];

    const layouts = sampleLayouts(
      defenderView(makePlay(CLUB_RUN_DEAL), Seat.West, knowledge),
      20,
      seededRandom(7),
    );

    for (const layout of layouts) {
      const southLengths = layout[Seat.South].map(suitLength);
      expect(
        southLengths.filter((length) => length === 2).length,
      ).toBeLessThanOrEqual(1);
    }
  });
});
