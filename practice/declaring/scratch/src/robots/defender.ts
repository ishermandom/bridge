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
// Among cards that average the same, carding.ts chooses by SAYC convention.

import { SeatKnowledge } from "../bidder/types";
import { Card, Deal, Rank, Seat, Suit, cardKey, ranksOf } from "../model/cards";
import { Play, legalCards, nextToPlay, remainingHands } from "../model/play";
import { positionWithHands } from "../solver/positions";
import { Solver } from "../solver/types";
import { cardFromTies } from "./carding";
import { defenderView, sampleLayouts } from "./sampling";

/** Layouts imagined per decision: enough to steady the averages. */
const SAMPLE_COUNT = 40;

/** Cards whose averages differ by less than this count as tied. */
const TIE_TOLERANCE = 1e-9;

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
    return cardFromTies(play, groups[0], groups);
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
  return cardFromTies(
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
export function equivalentGroups(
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
