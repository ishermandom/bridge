// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// Imagining layouts from one defender's point of view.
//
// A defender knows its own cards, dummy's once dummy is down, every card
// played, which suits each player has shown out of, what the auction showed,
// and what its partner's signals said. Everything else is unknown, and a sample deals the unknown cards to
// the hidden hands consistently with all of that. The real deal is never
// consulted beyond what the defender could see; this is what keeps the robots
// from playing as if they could see through the backs of the cards.

import { HonorRequirement, SeatKnowledge } from "../bidder/types";
import {
  ACE,
  Card,
  Deal,
  EMPTY_HAND,
  Hand,
  Holding,
  Rank,
  SEATS,
  SUITS,
  Seat,
  Suit,
  cardCount,
  fullDeck,
  highCardPoints,
  holds,
  partnerOf,
  ranksOf,
  shuffle,
  suitLength,
  withCard,
} from "../model/cards";
import {
  Play,
  cardsPlayedBy,
  remainingHands,
  tricksOf,
  voidsShown,
} from "../model/play";
import { HIGHEST_SIGNAL_RANK, SignalKind, signalsHigh } from "./carding";

/** Everything one defender knows, and nothing it doesn't. */
export interface DefenderView {
  readonly seat: Seat;
  /** Unplayed cards for the seats whose cards the defender can see. */
  readonly visibleHands: ReadonlyMap<Seat, Hand>;
  /** The seats whose unplayed cards the defender must imagine. */
  readonly hiddenSeats: readonly Seat[];
  /** How many unplayed cards each seat holds, indexed by seat. */
  readonly remainingCounts: readonly number[];
  /** The cards no visible hand holds and no one has played. */
  readonly unknownCards: readonly Card[];
  /** Each seat's played cards, as a hand, indexed by seat. */
  readonly played: readonly Hand[];
  readonly voids: readonly ReadonlySet<Suit>[];
  readonly knowledge: readonly SeatKnowledge[];
  readonly partnerSignals: readonly Signal[];
}

/**
 * A signal the defender's partner gave: its first card in a side suit, a spot
 * card played following suit to someone else's lead.
 */
interface Signal {
  readonly suit: Suit;
  readonly rank: Rank;
  readonly kind: SignalKind;
}

export function defenderView(
  play: Play,
  seat: Seat,
  knowledge: readonly SeatKnowledge[],
): DefenderView {
  const remaining = remainingHands(play);
  const dummy = partnerOf(play.contract.declarer);
  const isDummyVisible = play.plays.length > 0;

  const visibleHands = new Map<Seat, Hand>([[seat, remaining[seat]]]);
  if (isDummyVisible && dummy !== seat) {
    visibleHands.set(dummy, remaining[dummy]);
  }
  const hiddenSeats = SEATS.filter((other) => !visibleHands.has(other));

  const played = SEATS.map((other) =>
    cardsPlayedBy(play, other).reduce<Hand>(withCard, EMPTY_HAND),
  );
  const unknownCards = fullDeck().filter(
    (card) =>
      ![...visibleHands.values()].some((hand) => holds(hand, card)) &&
      !played.some((hand) => holds(hand, card)),
  );

  return {
    seat,
    visibleHands,
    hiddenSeats,
    remainingCounts: remaining.map(cardCount),
    unknownCards,
    played,
    voids: voidsShown(play),
    knowledge,
    partnerSignals: partnerSignals(play, seat),
  };
}

/** The signals `seat`'s partner has given so far, as `Signal` describes. */
function partnerSignals(play: Play, seat: Seat): Signal[] {
  const partner = partnerOf(seat);
  const signals: Signal[] = [];
  const suitsPlayed = new Set<Suit>();
  for (const trick of tricksOf(play)) {
    const ledSuit = trick.cards[0].card.suit;
    for (const [position, played] of trick.cards.entries()) {
      const { suit, rank } = played.card;
      if (played.seat !== partner || suitsPlayed.has(suit)) {
        continue;
      }
      suitsPlayed.add(suit);
      const isSignal =
        position > 0 &&
        suit === ledSuit &&
        (suit as number) !== (play.contract.strain as number) &&
        rank <= HIGHEST_SIGNAL_RANK;
      if (isSignal) {
        const kind =
          trick.leader === seat ? SignalKind.Attitude : SignalKind.Count;
        signals.push({ suit, rank, kind });
      }
    }
  }
  return signals;
}

/** How strictly a sample must agree with what the defender was told. */
enum Strictness {
  /** Everything the auction showed, and partner's signals. */
  Full,
  /** Everything the auction showed. */
  WithoutSignals,
  /** The auction's suit lengths, honors, and balance, but not its points. */
  ShapeOnly,
  /** Nothing from the auction. */
  PlayOnly,
}

/** Attempts per sample wanted before relaxing to the next strictness. */
const ATTEMPTS_PER_SAMPLE = 400;

const TEN: Rank = 10;
const QUEEN: Rank = 12;
const KING: Rank = 13;

/**
 * Points beyond the auction's range still accepted. The bidder's ranges count
 * points its own way (length or support points, say), so about a tenth of
 * real hands fall outside the range it shows, nearly all within two points.
 */
const HIGH_CARD_POINT_SLACK = 2;

/**
 * Up to `count` layouts consistent with `view`, each giving every seat its
 * unplayed cards: the visible hands as they are, the hidden ones imagined.
 *
 * Voids shown in play always hold, since play proves them. The auction's
 * picture holds wherever enough such layouts turn up quickly; when it can't
 * be met (the bidder may have misdescribed a hand, or play may have
 * contradicted it), the remaining samples relax first partner's signals, then
 * the point range, and then the rest: suit lengths, honors, and balance.
 */
export function sampleLayouts(
  view: DefenderView,
  count: number,
  random: () => number,
): Deal[] {
  const plan = placementPlan(view);
  const samples: Deal[] = [];
  for (const strictness of [
    Strictness.Full,
    Strictness.WithoutSignals,
    Strictness.ShapeOnly,
    Strictness.PlayOnly,
  ]) {
    const attemptBudget = (count - samples.length) * ATTEMPTS_PER_SAMPLE;
    for (
      let attempt = 0;
      attempt < attemptBudget && samples.length < count;
      attempt++
    ) {
      const layout = randomLayout(view, plan, random);
      const isAcceptable =
        view.hiddenSeats.every((seat) =>
          agreesWithAuction(view, seat, layout[seat], strictness),
        ) &&
        (strictness !== Strictness.Full || agreesWithSignals(view, layout));
      if (isAcceptable) {
        samples.push(layout);
      }
    }
  }
  return samples;
}

/**
 * Which unknown cards must go to one particular hidden seat, because every
 * other hidden seat has shown out of the suit, and which may go anywhere.
 */
interface PlacementPlan {
  readonly forced: ReadonlyMap<Seat, readonly Card[]>;
  readonly free: readonly Card[];
}

function placementPlan(view: DefenderView): PlacementPlan {
  const forced = new Map<Seat, Card[]>(
    view.hiddenSeats.map((seat) => [seat, []]),
  );
  const free: Card[] = [];
  for (const card of view.unknownCards) {
    const eligible = view.hiddenSeats.filter(
      (seat) => !view.voids[seat].has(card.suit),
    );
    if (eligible.length === 0) {
      throw new Error(
        `Every hidden seat has shown out of the suit of ` +
          `${JSON.stringify(card)}, yet the card is unplayed`,
      );
    }
    if (eligible.length === 1) {
      forced.get(eligible[0])?.push(card);
    } else if (eligible.length === view.hiddenSeats.length) {
      free.push(card);
    } else {
      // Only reachable with three hidden seats, which happens solely before
      // the opening lead, when no one can have shown out yet.
      throw new Error(
        `Unsupported void pattern for ${JSON.stringify(card)}: ` +
          `eligible seats ${eligible.join(",")}`,
      );
    }
  }
  for (const seat of view.hiddenSeats) {
    const forcedCount = forced.get(seat)?.length ?? 0;
    if (forcedCount > view.remainingCounts[seat]) {
      throw new Error(
        `Seat ${seat} must hold ${forcedCount} cards but has only ` +
          `${view.remainingCounts[seat]} left`,
      );
    }
  }
  return { forced, free };
}

/**
 * A uniformly random layout among those that respect the voids: forced cards
 * go where they must, and the free cards are shuffled into the space left.
 */
function randomLayout(
  view: DefenderView,
  plan: PlacementPlan,
  random: () => number,
): Deal {
  const free = shuffle([...plan.free], random);
  const hands: Hand[] = SEATS.map(
    (seat) => view.visibleHands.get(seat) ?? EMPTY_HAND,
  );
  let next = 0;
  for (const seat of view.hiddenSeats) {
    const forced = plan.forced.get(seat) ?? [];
    let hand = forced.reduce<Hand>(withCard, EMPTY_HAND);
    for (let i = forced.length; i < view.remainingCounts[seat]; i++) {
      hand = withCard(hand, free[next++]);
    }
    hands[seat] = hand;
  }
  return hands;
}

function agreesWithAuction(
  view: DefenderView,
  seat: Seat,
  remaining: Hand,
  strictness: Strictness,
): boolean {
  if (strictness === Strictness.PlayOnly) {
    return true;
  }

  // The auction describes the original thirteen cards.
  const original = SUITS.map(
    (suit) => remaining[suit] | view.played[seat][suit],
  ) as unknown as Hand;
  const {
    highCardPoints: allowedPoints,
    lengths,
    honors,
    isBalanced,
  } = view.knowledge[seat];
  for (const suit of SUITS) {
    const length = suitLength(original[suit]);
    if (length < lengths[suit][0] || length > lengths[suit][1]) {
      return false;
    }
    if (!meetsHonorRequirement(original[suit], honors[suit])) {
      return false;
    }
  }
  const doubletonCount = SUITS.filter(
    (suit) => suitLength(original[suit]) === 2,
  ).length;
  if (isBalanced && doubletonCount > 1) {
    return false;
  }
  if (strictness === Strictness.ShapeOnly) {
    return true;
  }

  const points = highCardPoints(original);
  return (
    points >= allowedPoints[0] - HIGH_CARD_POINT_SLACK &&
    points <= allowedPoints[1] + HIGH_CARD_POINT_SLACK
  );
}

/** Whether `holding` has the honors `requirement` asks for; see its enum. */
function meetsHonorRequirement(
  holding: Holding,
  requirement: HonorRequirement,
): boolean {
  const ranks = ranksOf(holding);
  const countFrom = (lowest: Rank) =>
    ranks.filter((rank) => rank >= lowest).length;
  switch (requirement) {
    case HonorRequirement.None:
      return true;
    case HonorRequirement.ThirdRoundStopper:
      return ranks.length >= 3
        ? ranks[0] >= QUEEN
        : ranks.includes(ACE) ||
            (ranks.includes(KING) && ranks.includes(QUEEN));
    case HonorRequirement.ThreeOfTopFive:
      return countFrom(TEN) >= 3 || countFrom(QUEEN) >= 2;
    case HonorRequirement.TwoOfTopThree:
      return countFrom(QUEEN) >= 2;
  }
}

/**
 * Whether partner's hand in `layout` agrees with each signal partner gave, by
 * the rule partner signals with (see `signalsHigh`). A signal is high when the
 * card wasn't partner's lowest spot card in the suit. With fewer than two spot
 * cards partner couldn't have signalled either way, so nothing is read.
 */
function agreesWithSignals(view: DefenderView, layout: Deal): boolean {
  const partner = partnerOf(view.seat);
  return view.partnerSignals.every((signal) => {
    const original =
      layout[partner][signal.suit] | view.played[partner][signal.suit];
    const holding = ranksOf(original);
    const spots = holding.filter((rank) => rank <= HIGHEST_SIGNAL_RANK);
    if (spots.length < 2) {
      return true;
    }
    const wasHigh = signal.rank !== spots[spots.length - 1];
    return wasHigh === signalsHigh(signal.kind, holding);
  });
}
