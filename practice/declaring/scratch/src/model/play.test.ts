// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

import { describe, expect, it } from "vitest";
import { Doubling, Strain, finalContract, parseCall } from "./auction";
import { Deal, Seat, Suit } from "./cards";
import {
  Play,
  legalCards,
  nextToPlay,
  tricksOf,
  voidsShown,
  withCardPlayed,
} from "./play";
import { duplicateScore } from "./scoring";

function holding(ranks: string): number {
  return [...ranks].reduce(
    (bits, character) => bits | (1 << "  23456789TJQKA".indexOf(character)),
    0,
  );
}

/** A two-card ending: each seat holds a spade and a heart. */
function makeEnding(strain: Strain): Play {
  const deal: Deal = [
    [holding("A"), holding("2"), 0, 0],
    [holding("3"), holding("K"), 0, 0],
    [holding("4"), holding("3"), 0, 0],
    [holding("5"), holding("4"), 0, 0],
  ];
  return {
    deal,
    contract: {
      level: 1,
      strain,
      doubling: Doubling.Undoubled,
      declarer: Seat.South,
    },
    plays: [],
  };
}

describe("play", () => {
  it("has declarer's left-hand opponent lead first", () => {
    expect(nextToPlay(makeEnding(Strain.NoTrump))).toBe(Seat.West);
  });

  it("requires following suit when able", () => {
    const afterLead = withCardPlayed(makeEnding(Strain.NoTrump), {
      suit: Suit.Hearts,
      rank: 4,
    });

    expect(legalCards(afterLead)).toEqual([{ suit: Suit.Hearts, rank: 2 }]);
  });

  it("gives the trick to a trump over a higher card of the suit led", () => {
    let play = makeEnding(Strain.Spades);
    play = withCardPlayed(play, { suit: Suit.Hearts, rank: 4 }); // West
    play = withCardPlayed(play, { suit: Suit.Hearts, rank: 2 }); // North
    play = withCardPlayed(play, { suit: Suit.Hearts, rank: 13 }); // East
    play = withCardPlayed(play, { suit: Suit.Hearts, rank: 3 }); // South

    // Every seat followed suit, so East's king wins and leads next.
    expect(tricksOf(play)[0].winner).toBe(Seat.East);
    expect(nextToPlay(play)).toBe(Seat.East);
  });

  it("records a void when a player fails to follow suit", () => {
    const deal: Deal = [
      [holding("A"), holding("2"), 0, 0],
      [holding("32"), 0, 0, 0],
      [holding("4"), holding("3"), 0, 0],
      [holding("5"), holding("4"), 0, 0],
    ];
    let play: Play = {
      deal,
      contract: {
        level: 1,
        strain: Strain.Spades,
        doubling: Doubling.Undoubled,
        declarer: Seat.South,
      },
      plays: [],
    };
    play = withCardPlayed(play, { suit: Suit.Hearts, rank: 4 }); // West
    play = withCardPlayed(play, { suit: Suit.Hearts, rank: 2 }); // North
    play = withCardPlayed(play, { suit: Suit.Spades, rank: 2 }); // East ruffs

    expect([...voidsShown(play)[Seat.East]]).toEqual([Suit.Hearts]);
    expect(tricksOf(play)[0].winner).toBeUndefined();
  });

  it("rejects an illegal card", () => {
    const afterLead = withCardPlayed(makeEnding(Strain.NoTrump), {
      suit: Suit.Hearts,
      rank: 4,
    });

    expect(() =>
      withCardPlayed(afterLead, { suit: Suit.Spades, rank: 14 }),
    ).toThrow(/Illegal/);
  });
});

describe("finalContract", () => {
  it("makes declarer the partner who first named the strain", () => {
    const calls = [
      ["N", "1H"],
      ["E", "P"],
      ["S", "1S"],
      ["W", "P"],
      ["N", "2S"],
      ["E", "X"],
      ["S", "4S"],
      ["W", "P"],
      ["N", "P"],
      ["E", "P"],
    ].map(([seat, call]) => ({
      seat: "NESW".indexOf(seat),
      call: parseCall(call),
      explanation: undefined,
    }));

    expect(finalContract(calls)).toEqual({
      level: 4,
      strain: Strain.Spades,
      doubling: Doubling.Undoubled,
      declarer: Seat.South,
    });
  });

  it("is undefined when all four pass", () => {
    const calls = [0, 1, 2, 3].map((seat) => ({
      seat,
      call: parseCall("P"),
      explanation: undefined,
    }));

    expect(finalContract(calls)).toBeUndefined();
  });
});

describe("duplicateScore", () => {
  const contract = (
    level: number,
    strain: Strain,
    doubling = Doubling.Undoubled,
  ) => ({
    level,
    strain,
    doubling,
    declarer: Seat.South,
  });

  it("scores a nonvulnerable major game with an overtrick", () => {
    expect(duplicateScore(contract(4, Strain.Spades), 11, false)).toBe(450);
  });

  it("scores a vulnerable notrump game", () => {
    expect(duplicateScore(contract(3, Strain.NoTrump), 9, true)).toBe(600);
  });

  it("scores a minor partscore", () => {
    expect(duplicateScore(contract(2, Strain.Diamonds), 8, false)).toBe(90);
  });

  it("scores a doubled partscore that reaches game", () => {
    expect(
      duplicateScore(contract(2, Strain.Hearts, Doubling.Doubled), 8, false),
    ).toBe(470);
  });

  it("scores a small slam", () => {
    expect(duplicateScore(contract(6, Strain.Hearts), 12, true)).toBe(1430);
  });

  it("penalizes undoubled undertricks by vulnerability", () => {
    expect(duplicateScore(contract(4, Strain.Hearts), 8, true)).toBe(-200);
  });

  it("penalizes doubled nonvulnerable undertricks on the sliding scale", () => {
    // 100, then 200 and 200, then 300.
    expect(
      duplicateScore(contract(4, Strain.Spades, Doubling.Doubled), 6, false),
    ).toBe(-800);
  });
});
