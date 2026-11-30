// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

import { describe, expect, it } from "vitest";
import { Doubling, Strain } from "../model/auction";
import { Card, Deal, Hand, Seat, Suit } from "../model/cards";
import { Play, withCardPlayed } from "../model/play";
import { cardFromTies } from "./carding";

/** A hand from PBN-style text, spades first: `AKQ.QJT.AKQJ.AKQ`. */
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

/** Cards of one suit, as a list of tied cards: `cards(Suit.Spades, "8742")`. */
function cards(suit: Suit, rankCharacters: string): Card[] {
  return [...rankCharacters].map((character) => card(suit, character));
}

/** Each card its own group: no sequence of honors among them. */
function singletonGroups(tied: readonly Card[]): Card[][] {
  return tied.map((tiedCard) => [tiedCard]);
}

/** South declares `strain` with the given cards played so far, in order. */
function buildPlay(deal: Deal, strain: Strain, playedCards: Card[]): Play {
  const start: Play = {
    deal,
    contract: {
      level: 3,
      strain,
      doubling: Doubling.Undoubled,
      declarer: Seat.South,
    },
    plays: [],
  };
  return playedCards.reduce(withCardPlayed, start);
}

// West, on lead against South, holds K8742 Q73 853 94.
const LEAD_DEAL: Deal = [
  hand("AQJ.AKJ.AKQJ.AKQ"),
  hand("T96.T98.T97.JT87"),
  hand("53.6542.642.6532"),
  hand("K8742.Q73.853.94"),
];

// East, following, holds 8642 A983 T98 J9; dummy, North, has the high cards.
const FOLLOW_DEAL: Deal = [
  hand("AKQ.QJT.AKQJ.AKQ"),
  hand("8642.A983.T98.J9"),
  hand("JT9.72.7654.8765"),
  hand("753.K654.32.T432"),
];

// West leads a club, which dummy's ace wins, so dummy leads the second trick.
const DUMMY_WINS_TRICK_ONE = [
  card(Suit.Clubs, "2"),
  card(Suit.Clubs, "A"),
  card(Suit.Clubs, "9"),
  card(Suit.Clubs, "5"),
];

describe("cardFromTies when leading", () => {
  it("leads fourth best from five to an honor", () => {
    const play = buildPlay(LEAD_DEAL, Strain.NoTrump, []);
    const tied = cards(Suit.Spades, "8742");

    expect(cardFromTies(play, tied, singletonGroups(tied))).toEqual(
      card(Suit.Spades, "4"),
    );
  });

  it("leads low from three to an honor", () => {
    const play = buildPlay(LEAD_DEAL, Strain.NoTrump, []);
    const tied = cards(Suit.Hearts, "73");

    expect(cardFromTies(play, tied, singletonGroups(tied))).toEqual(
      card(Suit.Hearts, "3"),
    );
  });

  it("leads the top of three small", () => {
    const play = buildPlay(LEAD_DEAL, Strain.NoTrump, []);
    const tied = cards(Suit.Diamonds, "853");

    expect(cardFromTies(play, tied, singletonGroups(tied))).toEqual(
      card(Suit.Diamonds, "8"),
    );
  });

  it("leads the top of a doubleton", () => {
    const play = buildPlay(LEAD_DEAL, Strain.NoTrump, []);
    const tied = cards(Suit.Clubs, "94");

    expect(cardFromTies(play, tied, singletonGroups(tied))).toEqual(
      card(Suit.Clubs, "9"),
    );
  });

  it("leads the lowest tied card when fourth best isn't tied", () => {
    const play = buildPlay(LEAD_DEAL, Strain.NoTrump, []);
    const tied = cards(Suit.Spades, "82");

    expect(cardFromTies(play, tied, singletonGroups(tied))).toEqual(
      card(Suit.Spades, "2"),
    );
  });
});

describe("cardFromTies when following suit", () => {
  it("encourages partner's suit with a high spot card when holding an honor", () => {
    const play = buildPlay(FOLLOW_DEAL, Strain.NoTrump, [
      card(Suit.Hearts, "4"),
      card(Suit.Hearts, "T"),
    ]);
    const tied = cards(Suit.Hearts, "983");

    expect(cardFromTies(play, tied, singletonGroups(tied))).toEqual(
      card(Suit.Hearts, "9"),
    );
  });

  it("discourages partner's suit with its lowest card without an honor", () => {
    const play = buildPlay(FOLLOW_DEAL, Strain.NoTrump, [
      card(Suit.Diamonds, "3"),
      card(Suit.Diamonds, "J"),
    ]);
    const tied = cards(Suit.Diamonds, "T98");

    expect(cardFromTies(play, tied, singletonGroups(tied))).toEqual(
      card(Suit.Diamonds, "8"),
    );
  });

  it("shows an even count with a high card when dummy leads", () => {
    const play = buildPlay(FOLLOW_DEAL, Strain.NoTrump, [
      ...DUMMY_WINS_TRICK_ONE,
      card(Suit.Spades, "A"),
    ]);
    const tied = cards(Suit.Spades, "8642");

    expect(cardFromTies(play, tied, singletonGroups(tied))).toEqual(
      card(Suit.Spades, "8"),
    );
  });

  it("shows an odd count with its lowest card when dummy leads", () => {
    const play = buildPlay(FOLLOW_DEAL, Strain.NoTrump, [
      ...DUMMY_WINS_TRICK_ONE,
      card(Suit.Diamonds, "A"),
    ]);
    const tied = cards(Suit.Diamonds, "T98");

    expect(cardFromTies(play, tied, singletonGroups(tied))).toEqual(
      card(Suit.Diamonds, "8"),
    );
  });

  it("gives no count in trumps", () => {
    const play = buildPlay(FOLLOW_DEAL, Strain.Spades, [
      ...DUMMY_WINS_TRICK_ONE,
      card(Suit.Spades, "A"),
    ]);
    const tied = cards(Suit.Spades, "8642");

    expect(cardFromTies(play, tied, singletonGroups(tied))).toEqual(
      card(Suit.Spades, "2"),
    );
  });

  it("follows low the second time in a suit, finishing a high-low", () => {
    const play = buildPlay(FOLLOW_DEAL, Strain.NoTrump, [
      ...DUMMY_WINS_TRICK_ONE,
      card(Suit.Spades, "A"),
      card(Suit.Spades, "8"),
      card(Suit.Spades, "9"),
      card(Suit.Spades, "3"),
      card(Suit.Spades, "K"),
    ]);
    const tied = cards(Suit.Spades, "642");

    expect(cardFromTies(play, tied, singletonGroups(tied))).toEqual(
      card(Suit.Spades, "2"),
    );
  });
});

describe("cardFromTies when discarding", () => {
  it("discards its lowest card", () => {
    const play = buildPlay(FOLLOW_DEAL, Strain.NoTrump, [
      ...DUMMY_WINS_TRICK_ONE,
      card(Suit.Clubs, "K"),
      card(Suit.Clubs, "J"),
      card(Suit.Clubs, "6"),
      card(Suit.Clubs, "3"),
      card(Suit.Clubs, "Q"),
    ]);
    const tied = cards(Suit.Hearts, "983");

    expect(cardFromTies(play, tied, singletonGroups(tied))).toEqual(
      card(Suit.Hearts, "3"),
    );
  });
});
