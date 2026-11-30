// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// How a robot defender chooses among cards that are equally good.
//
// The defender's solver finds the cards that average the most tricks, and often
// several tie, small cards most of all. Human defenders then card by
// convention, and declarer reads those conventions: the spot card led shows
// the leader's length (fourth best, and with it the Rule of 11), and a
// defender's first card in a suit signals. The robots card the way a SAYC
// partnership would, so the player can practice reading them:
//
// - **Leads**: top of a sequence of honors; otherwise fourth best from four or
//   more, low from three to an honor, top from three small, and top of a
//   doubleton.
// - **Following suit**, the first time in that suit and never in trumps:
//   attitude when partner led (a high spot card encourages, with the ace, king,
//   or queen), count when declarer or dummy led (high, then low, with an even
//   number).
// - **Everything else**, discards included: the lowest card.
//
// The robots read these signals from their partner too; see sampling.ts.

import { Card, Rank, Seat, partnerOf, ranksOf } from "../model/cards";
import {
  Play,
  currentTrickCards,
  nextToPlay,
  remainingHands,
} from "../model/play";

/** Ranks from the ten up count as honors for leading top of a sequence. */
const LOWEST_SEQUENCE_HONOR: Rank = 10;

/** A three-card suit topped by the jack or better is "three to an honor". */
const LOWEST_LEAD_HONOR: Rank = 11;

/** Holding the queen or better in partner's suit, a defender encourages. */
const LOWEST_ENCOURAGING_HONOR: Rank = 12;

/** The highest card a defender signals with; honors cost too much to spend. */
export const HIGHEST_SIGNAL_RANK: Rank = 9;

/** What a defender's first card in a side suit, following suit, signals. */
export enum SignalKind {
  /** On partner's lead: whether the defender likes the suit. */
  Attitude,
  /** On declarer's or dummy's lead: whether the defender holds an even number. */
  Count,
}

/**
 * Whether a defender holding `holding` in the suit, highest first, signals
 * with a high spot card: for attitude, with the ace, king, or queen; for
 * count, with an even number of cards.
 */
export function signalsHigh(kind: SignalKind, holding: readonly Rank[]) {
  return kind === SignalKind.Attitude
    ? holding[0] >= LOWEST_ENCOURAGING_HONOR
    : holding.length % 2 === 0;
}

/**
 * The card to play from `tied`, a set of equally good cards in one suit, by
 * the conventions above. `groups` splits the legal cards into groups that are
 * interchangeable in every layout, highest first; a sequence of honors is one
 * such group. For example, leading from K8742 with the small cards tied, the
 * robot leads the 4.
 */
export function cardFromTies(
  play: Play,
  tied: readonly Card[],
  groups: readonly (readonly Card[])[],
): Card {
  const seat = nextToPlay(play);
  if (seat === undefined) {
    throw new Error("No card to choose: the play is complete");
  }
  const suit = tied[0].suit;
  const holding = ranksOf(remainingHands(play)[seat][suit]);
  const lowest = tied.reduce((a, b) => (b.rank < a.rank ? b : a));
  const trick = currentTrickCards(play);

  if (trick.length === 0) {
    return leadCard(holding, tied, groups) ?? lowest;
  }
  const isFollowingSuit = trick[0].card.suit === suit;
  const isTrump = (suit as number) === (play.contract.strain as number);
  if (!isFollowingSuit || isTrump || hasPlayedSuit(play, seat, suit)) {
    return lowest;
  }

  const kind =
    trick[0].seat === partnerOf(seat) ? SignalKind.Attitude : SignalKind.Count;
  const highSpot = tied
    .filter((card) => card.rank <= HIGHEST_SIGNAL_RANK)
    .reduce<Card | undefined>(
      (best, card) =>
        best === undefined || card.rank > best.rank ? card : best,
      undefined,
    );
  return signalsHigh(kind, holding) && highSpot !== undefined
    ? highSpot
    : lowest;
}

/**
 * The conventional lead among `tied`, or undefined when it isn't one of them.
 * `holding` is the leader's whole suit, highest first.
 */
function leadCard(
  holding: readonly Rank[],
  tied: readonly Card[],
  groups: readonly (readonly Card[])[],
): Card | undefined {
  const honorSequence = groups.find(
    (group) =>
      group.length >= 2 &&
      group[0].rank >= LOWEST_SEQUENCE_HONOR &&
      group.every((card) => tied.includes(card)),
  );
  if (honorSequence !== undefined) {
    return honorSequence[0];
  }
  const leadRank = conventionalLeadRank(holding);
  return tied.find((card) => card.rank === leadRank);
}

/** The spot card a SAYC defender leads from `holding`, highest first. */
function conventionalLeadRank(holding: readonly Rank[]): Rank {
  if (holding.length <= 2) {
    return holding[0];
  }
  if (holding.length === 3) {
    return holding[0] >= LOWEST_LEAD_HONOR ? holding[2] : holding[0];
  }
  return holding[3];
}

/** Whether `seat` has already played a card of `suit` in an earlier trick. */
function hasPlayedSuit(play: Play, seat: Seat, suit: Card["suit"]): boolean {
  const trickCardCount = currentTrickCards(play).length;
  const earlierPlays = play.plays.slice(0, play.plays.length - trickCardCount);
  return earlierPlays.some(
    (played) => played.seat === seat && played.card.suit === suit,
  );
}
