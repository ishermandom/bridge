// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// The card play: which cards are legal, who wins each trick, and whose turn it
// is.
//
// The play is stored as nothing more than the deal, the contract, and the list
// of cards played in order; everything else (tricks, turn, remaining hands) is
// derived from those. Undo is then just a shorter list.

import { Contract, Strain, openingLeader } from "./auction";
import {
  Card,
  Deal,
  Hand,
  SEATS,
  Seat,
  Suit,
  areSameSide,
  cardsOf,
  leftOf,
  sameCard,
  withoutCard,
} from "./cards";

export interface PlayedCard {
  readonly seat: Seat;
  readonly card: Card;
}

export interface Trick {
  readonly leader: Seat;
  readonly cards: readonly PlayedCard[];
  /** The trick's winner, once all four cards are in. */
  readonly winner: Seat | undefined;
}

export interface Play {
  readonly deal: Deal;
  readonly contract: Contract;
  readonly plays: readonly PlayedCard[];
}

/** The card that wins `cards` (one complete or partial trick), under `trump`. */
export function winningCard(
  cards: readonly PlayedCard[],
  trump: Strain,
): PlayedCard {
  let best = cards[0];
  for (const played of cards.slice(1)) {
    const isTrumping =
      trump !== Strain.NoTrump &&
      played.card.suit === (trump as number) &&
      best.card.suit !== (trump as number);
    const isHigherInSuit =
      played.card.suit === best.card.suit && played.card.rank > best.card.rank;
    if (isTrumping || isHigherInSuit) {
      best = played;
    }
  }
  return best;
}

/** The play grouped into tricks, the last one possibly incomplete. */
export function tricksOf(play: Play): Trick[] {
  const tricks: Trick[] = [];
  let leader = openingLeader(play.contract);
  for (let start = 0; start < play.plays.length; start += 4) {
    const cards = play.plays.slice(start, start + 4);
    const winner =
      cards.length === 4
        ? winningCard(cards, play.contract.strain).seat
        : undefined;
    tricks.push({ leader, cards, winner });
    if (winner !== undefined) {
      leader = winner;
    }
  }
  return tricks;
}

/** The cards of the trick in progress: empty between tricks. */
export function currentTrickCards(play: Play): readonly PlayedCard[] {
  return play.plays.slice(play.plays.length - (play.plays.length % 4));
}

export function isComplete(play: Play): boolean {
  return play.plays.length === 52;
}

/** The seat due to play next. Undefined once all 52 cards are played. */
export function nextToPlay(play: Play): Seat | undefined {
  if (isComplete(play)) {
    return undefined;
  }
  const tricks = tricksOf(play);
  const last = tricks.at(-1);
  if (last === undefined) {
    return openingLeader(play.contract);
  }
  if (last.winner !== undefined) {
    return last.winner;
  }
  const lastPlayed = last.cards[last.cards.length - 1];
  return leftOf(lastPlayed.seat);
}

/** Each seat's unplayed cards. */
export function remainingHands(play: Play): Hand[] {
  const hands = [...play.deal];
  for (const { seat, card } of play.plays) {
    hands[seat] = withoutCard(hands[seat], card);
  }
  return hands;
}

/** The cards `seat` has played so far, in order. */
export function cardsPlayedBy(play: Play, seat: Seat): Card[] {
  return play.plays
    .filter((played) => played.seat === seat)
    .map((played) => played.card);
}

/** The cards the player to move may play: following suit when able. */
export function legalCards(play: Play): Card[] {
  const seat = nextToPlay(play);
  if (seat === undefined) {
    return [];
  }
  const hand = remainingHands(play)[seat];
  const trick = currentTrickCards(play);
  if (trick.length > 0) {
    const ledSuit = trick[0].card.suit;
    if (hand[ledSuit] !== 0) {
      return cardsOf(hand).filter((card) => card.suit === ledSuit);
    }
  }
  return cardsOf(hand);
}

export function isLegal(play: Play, card: Card): boolean {
  return legalCards(play).some((legal) => sameCard(legal, card));
}

/** The play with one more card added; throws if the card is illegal. */
export function withCardPlayed(play: Play, card: Card): Play {
  const seat = nextToPlay(play);
  if (seat === undefined || !isLegal(play, card)) {
    throw new Error(
      `Illegal play ${JSON.stringify(card)} by seat ${seat} after ` +
        `${play.plays.length} cards`,
    );
  }
  return { ...play, plays: [...play.plays, { seat, card }] };
}

/** Tricks won so far by the declaring side. */
export function declarerTricks(play: Play): number {
  return tricksOf(play).filter(
    (trick) =>
      trick.winner !== undefined &&
      areSameSide(trick.winner, play.contract.declarer),
  ).length;
}

/** Tricks won so far by the defending side. */
export function defenderTricks(play: Play): number {
  const completedTricks = Math.floor(play.plays.length / 4);
  return completedTricks - declarerTricks(play);
}

/** Tricks not yet won by either side. */
export function tricksRemaining(play: Play): number {
  return 13 - Math.floor(play.plays.length / 4);
}

/**
 * Suits each seat has shown out of: it discarded or ruffed when that suit was
 * led. Indexed by seat.
 */
export function voidsShown(play: Play): Set<Suit>[] {
  const voids = SEATS.map(() => new Set<Suit>());
  for (const trick of tricksOf(play)) {
    const ledSuit = trick.cards[0].card.suit;
    for (const { seat, card } of trick.cards.slice(1)) {
      if (card.suit !== ledSuit) {
        voids[seat].add(ledSuit);
      }
    }
  }
  return voids;
}
