// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// The robot defenders' card choice.
//
// A defender imagines many layouts consistent with what it knows (see
// sampling.ts), solves each double dummy, and plays the card that averages
// the most tricks for its side across them. Averaging tricks, rather than
// counting how often the contract is beaten, suits matchpoint scoring, where
// every overtrick counts.
//
// Among cards that average the same, the choice follows simple carding with no
// signals: lead the top of a sequence of honors, otherwise play the lowest.

import { SeatKnowledge } from "../bidder/types";
import { Card, Deal, Rank, Seat, Suit, cardKey, ranksOf } from "../model/cards";
import {
  Play,
  currentTrickCards,
  legalCards,
  nextToPlay,
  remainingHands,
} from "../model/play";
import { positionWithHands } from "../solver/positions";
import { Solver } from "../solver/types";
import { defenderView, sampleLayouts } from "./sampling";

/** Layouts imagined per decision: enough to steady the averages. */
const SAMPLE_COUNT = 40;

/** Cards whose averages differ by less than this count as tied. */
const TIE_TOLERANCE = 1e-9;

/** Ranks from the ten up count as honors for leading top of a sequence. */
const LOWEST_SEQUENCE_HONOR: Rank = 10;

export async function chooseDefenderCard(
  play: Play,
  knowledge: readonly SeatKnowledge[],
  solver: Solver,
  random: () => number,
): Promise<Card> {
  const seat = nextToPlay(play);
  if (seat === undefined) {
    throw new Error("No card to choose: the play is complete");
  }
  const legal = legalCards(play);
  const groups = equivalentGroups(remainingHands(play), seat, legal);
  if (groups.length === 1) {
    return preferredCard(play, groups[0], groups);
  }

  const view = defenderView(play, seat, knowledge);
  const layouts = sampleLayouts(view, SAMPLE_COUNT, random);
  const results = await solver.solveAll(
    layouts.map((layout) => positionWithHands(play, layout)),
  );

  const totals = new Map<string, number>();
  for (const result of results) {
    for (const { card, tricks } of result) {
      totals.set(cardKey(card), (totals.get(cardKey(card)) ?? 0) + tricks);
    }
  }
  const averageOf = (card: Card) =>
    (totals.get(cardKey(card)) ?? 0) / results.length;
  const bestAverage = Math.max(...legal.map(averageOf));
  const tied = legal.filter(
    (card) => averageOf(card) >= bestAverage - TIE_TOLERANCE,
  );

  // A tie across suits goes to a random one of them, so the robots don't
  // always discard from the same suit; within the suit, carding decides.
  const tiedSuits = [...new Set(tied.map((card) => card.suit))];
  const chosenSuit = tiedSuits[Math.floor(random() * tiedSuits.length)];
  return preferredCard(
    play,
    tied.filter((card) => card.suit === chosenSuit),
    groups,
  );
}

/**
 * The legal cards split into groups that are interchangeable for every
 * possible layout: same suit, with every card ranked between them either in
 * the defender's own hand or already played. Each group is highest first.
 */
function equivalentGroups(
  remaining: Deal,
  seat: Seat,
  legal: readonly Card[],
): Card[][] {
  const groups: Card[][] = [];
  for (const card of legal) {
    const previous = groups.at(-1)?.at(-1);
    const isTouching =
      previous !== undefined &&
      previous.suit === card.suit &&
      !isOutstandingBetween(
        remaining,
        seat,
        card.suit,
        card.rank,
        previous.rank,
      );
    if (isTouching) {
      groups[groups.length - 1].push(card);
    } else {
      groups.push([card]);
    }
  }
  return groups;
}

/** Whether another seat still holds a card ranked between `low` and `high`. */
function isOutstandingBetween(
  remaining: Deal,
  seat: Seat,
  suit: Suit,
  low: Rank,
  high: Rank,
): boolean {
  const othersHolding = remaining
    .filter((_, other) => other !== seat)
    .reduce((holding, hand) => holding | hand[suit], 0);
  return ranksOf(othersHolding).some((rank) => rank > low && rank < high);
}

/**
 * The card to play from `tied`, a set of equally good cards in one suit: when
 * leading, the top of a tied sequence of honors if there is one; otherwise
 * the lowest. `groups` are the equivalent groups `tied` is drawn from.
 */
function preferredCard(
  play: Play,
  tied: readonly Card[],
  groups: readonly (readonly Card[])[],
): Card {
  const lowest = tied.reduce((a, b) => (b.rank < a.rank ? b : a));
  const isLeading = currentTrickCards(play).length === 0;
  if (!isLeading) {
    return lowest;
  }
  const honorSequence = groups.find(
    (group) =>
      group.length >= 2 &&
      group[0].rank >= LOWEST_SEQUENCE_HONOR &&
      group.every((card) => tied.includes(card)),
  );
  return honorSequence?.[0] ?? lowest;
}
