// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// Cards, seats, hands, and deals, encoded the way the double-dummy solver
// encodes them, so a position passes to the solver without translation.
//
// A hand is four suit holdings; a holding is a bitmask with bit `rank` set for
// each card held, ranks running 2 (deuce) through 14 (ace). Suits and seats
// are numbered in the solver's order: spades 0 through clubs 3, and North 0
// clockwise through West 3.

export enum Suit {
  Spades = 0,
  Hearts = 1,
  Diamonds = 2,
  Clubs = 3,
}

export const SUITS: readonly Suit[] = [
  Suit.Spades,
  Suit.Hearts,
  Suit.Diamonds,
  Suit.Clubs,
];

export enum Seat {
  North = 0,
  East = 1,
  South = 2,
  West = 3,
}

export const SEATS: readonly Seat[] = [
  Seat.North,
  Seat.East,
  Seat.South,
  Seat.West,
];

/** A card rank: 2 for the deuce up through 14 for the ace. */
export type Rank = number;

export const ACE: Rank = 14;

export interface Card {
  readonly suit: Suit;
  readonly rank: Rank;
}

/** One suit's cards in a hand, as a bitmask with bit `rank` per card held. */
export type Holding = number;

/** A hand's four holdings, indexed by `Suit`. */
export type Hand = readonly [Holding, Holding, Holding, Holding];

/** All four hands, indexed by `Seat`. */
export type Deal = readonly Hand[];

export const EMPTY_HAND: Hand = [0, 0, 0, 0];

const SUIT_LETTERS = ["S", "H", "D", "C"] as const;
export const SUIT_GLYPHS = ["♠", "♥", "♦", "♣"] as const;
const SEAT_LETTERS = ["N", "E", "S", "W"] as const;
export const SEAT_NAMES = ["North", "East", "South", "West"] as const;

/** Rank characters indexed by rank, so `RANK_CHARACTERS[14]` is `A`. */
const RANK_CHARACTERS = "  23456789TJQKA";

/** The seat that plays after `seat`: one place clockwise. */
export function leftOf(seat: Seat): Seat {
  return (seat + 1) % 4;
}

export function partnerOf(seat: Seat): Seat {
  return (seat + 2) % 4;
}

export function isNorthSouth(seat: Seat): boolean {
  return seat === Seat.North || seat === Seat.South;
}

export function areSameSide(first: Seat, second: Seat): boolean {
  return isNorthSouth(first) === isNorthSouth(second);
}

export function seatLetter(seat: Seat): string {
  return SEAT_LETTERS[seat];
}

export function seatFromLetter(letter: string): Seat {
  const index = SEAT_LETTERS.indexOf(letter as (typeof SEAT_LETTERS)[number]);
  if (index < 0) {
    throw new Error(`Unknown seat letter: ${JSON.stringify(letter)}`);
  }
  return index;
}

export function suitLetter(suit: Suit): string {
  return SUIT_LETTERS[suit];
}

export function rankCharacter(rank: Rank): string {
  return RANK_CHARACTERS[rank];
}

/**
 * A rank as a screen reader should say it: `10` for the ten, which the site
 * otherwise shows as `T`, as card notation does, so that every rank is one
 * character wide.
 */
export function spokenRank(rank: Rank): string {
  return rank === 10 ? "10" : RANK_CHARACTERS[rank];
}

/** A stable string identity for a card, such as `SA` or `HT`. */
export function cardKey(card: Card): string {
  return SUIT_LETTERS[card.suit] + RANK_CHARACTERS[card.rank];
}

export function sameCard(first: Card, second: Card): boolean {
  return first.suit === second.suit && first.rank === second.rank;
}

export function holds(hand: Hand, card: Card): boolean {
  return (hand[card.suit] & (1 << card.rank)) !== 0;
}

export function withoutCard(hand: Hand, card: Card): Hand {
  const holdings = [...hand] as [Holding, Holding, Holding, Holding];
  holdings[card.suit] &= ~(1 << card.rank);
  return holdings;
}

export function withCard(hand: Hand, card: Card): Hand {
  const holdings = [...hand] as [Holding, Holding, Holding, Holding];
  holdings[card.suit] |= 1 << card.rank;
  return holdings;
}

/** The ranks in a holding, highest first. */
export function ranksOf(holding: Holding): Rank[] {
  const ranks: Rank[] = [];
  for (let rank = ACE; rank >= 2; rank--) {
    if (holding & (1 << rank)) {
      ranks.push(rank);
    }
  }
  return ranks;
}

/** A hand's cards, spades first and each suit highest first. */
export function cardsOf(hand: Hand): Card[] {
  return SUITS.flatMap((suit) =>
    ranksOf(hand[suit]).map((rank) => ({ suit, rank })),
  );
}

export function suitLength(holding: Holding): number {
  let count = 0;
  for (let bits = holding; bits; bits &= bits - 1) {
    count++;
  }
  return count;
}

export function cardCount(hand: Hand): number {
  return SUITS.reduce((total, suit) => total + suitLength(hand[suit]), 0);
}

/** Milton Work points: ace 4, king 3, queen 2, jack 1. */
export function highCardPoints(hand: Hand): number {
  let points = 0;
  for (const suit of SUITS) {
    for (const rank of ranksOf(hand[suit])) {
      points += Math.max(0, rank - 10);
    }
  }
  return points;
}

/** A hand in PBN order, spades first: `AKQ2.T98.765.432`. */
export function handToPbn(hand: Hand): string {
  return SUITS.map((suit) =>
    ranksOf(hand[suit]).map(rankCharacter).join(""),
  ).join(".");
}

/** Every card in the deck, spades first and each suit highest first. */
export function fullDeck(): Card[] {
  return SUITS.flatMap((suit) =>
    ranksOf(0x7ffc).map((rank) => ({ suit, rank })),
  );
}

/** Shuffles `items` in place (Fisher–Yates) and returns it. */
export function shuffle<T>(items: T[], random: () => number): T[] {
  for (let i = items.length - 1; i > 0; i--) {
    const j = Math.floor(random() * (i + 1));
    [items[i], items[j]] = [items[j], items[i]];
  }
  return items;
}

/** A uniformly random deal. */
export function randomDeal(random: () => number): Deal {
  const deck = shuffle(fullDeck(), random);
  const hands = SEATS.map((seat) =>
    deck
      .slice(seat * 13, seat * 13 + 13)
      .reduce<Hand>((hand, card) => withCard(hand, card), EMPTY_HAND),
  );
  return hands;
}
