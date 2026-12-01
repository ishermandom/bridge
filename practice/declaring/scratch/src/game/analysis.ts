// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// Double-dummy questions about the real deal: what the contract makes with
// best play, whether a claim holds, which plays cost a trick, and how best play
// goes from any point.

import { Card, SUITS, Seat, areSameSide, sameCard } from "../model/cards";
import {
  Play,
  isComplete,
  legalCards,
  nextToPlay,
  remainingHands,
  tricksRemaining,
  withCardPlayed,
} from "../model/play";
import { cardFromTies } from "../robots/carding";
import { equivalentGroups } from "../robots/defender";
import { actualPosition } from "../solver/positions";
import { Solver } from "../solver/types";
import { DoubleDummyTable } from "../solver/types";

export interface PlayVerdict {
  readonly seat: Seat;
  readonly card: Card;
  /** Tricks the card cost its side against best play: zero for a best card. */
  readonly cost: number;
  /** A card that would have cost nothing, when this one cost something. */
  readonly betterCard: Card | undefined;
}

export interface HandReview {
  readonly table: DoubleDummyTable;
  /** Declarer's tricks with best play by both sides from the opening lead. */
  readonly doubleDummyTricks: number;
  /** One verdict per card played, in order. */
  readonly verdicts: readonly PlayVerdict[];
}

/** The most tricks declarer's side can still take, counting the current one. */
export async function declarerMaximum(
  play: Play,
  solver: Solver,
): Promise<number> {
  const mover = nextToPlay(play);
  if (mover === undefined) {
    return 0;
  }
  const results = await solver.solve(actualPosition(play));
  const moverBest = Math.max(...results.map((result) => result.tricks));
  return areSameSide(mover, play.contract.declarer)
    ? moverBest
    : tricksRemaining(play) - moverBest;
}

/** Double-dummy verdicts on every card played so far. */
export async function reviewHand(
  play: Play,
  solver: Solver,
): Promise<HandReview> {
  const tablePromise = solver.table(play.deal);
  const openingPromise = solver.solve(actualPosition({ ...play, plays: [] }));
  const solved = await Promise.all(
    play.plays.map((_, index) =>
      solver.solve(
        actualPosition({ ...play, plays: play.plays.slice(0, index) }),
      ),
    ),
  );

  const verdicts = play.plays.map(({ seat, card }, index) => {
    const results = solved[index];
    const best = Math.max(...results.map((result) => result.tricks));
    const played = results.find((result) => sameCard(result.card, card));
    if (played === undefined) {
      throw new Error(
        `Solver gave no result for played card ${JSON.stringify(card)} ` +
          `at play ${index}`,
      );
    }
    const cost = best - played.tricks;
    const betterCard =
      cost > 0
        ? results.find((result) => result.tricks === best)?.card
        : undefined;
    return { seat, card, cost, betterCard };
  });

  // At the opening lead the defense is to move, so declarer gets the rest.
  const opening = await openingPromise;
  const defenseBest = Math.max(...opening.map((result) => result.tricks));
  return {
    table: await tablePromise,
    doubleDummyTricks: 13 - defenseBest,
    verdicts,
  };
}

/**
 * `play` played out to the last card with best play by all four seats, each
 * card keeping its side's double-dummy total. Among equally good cards the
 * line takes the first suit in the usual order, spades first, and then the
 * card the robot defenders would, so it reads like ordinary play: leading the
 * king from KQJ rather than the jack.
 */
export async function playOutDoubleDummy(
  play: Play,
  solver: Solver,
): Promise<Play> {
  let line = play;
  while (!isComplete(line)) {
    const seat = nextToPlay(line);
    if (seat === undefined) {
      throw new Error("An incomplete play has no seat to move");
    }
    const results = await solver.solve(actualPosition(line));
    const best = Math.max(...results.map((result) => result.tricks));
    const tied = results
      .filter((result) => result.tricks === best)
      .map((result) => result.card);
    const suit = SUITS.find((candidate) =>
      tied.some((card) => card.suit === candidate),
    );
    const groups = equivalentGroups(
      remainingHands(line),
      seat,
      legalCards(line),
    );
    const card = cardFromTies(
      line,
      tied.filter((tiedCard) => tiedCard.suit === suit),
      groups,
    );
    line = withCardPlayed(line, card);
  }
  return line;
}
