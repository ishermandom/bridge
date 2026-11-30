// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// What the bidding robot reports about an auction, in this app's own terms.

/** An inclusive range, `[minimum, maximum]`. */
export type Range = readonly [number, number];

/**
 * Honors a suit must hold, as the bidder requires them; weakest first.
 *
 * - `ThirdRoundStopper`: with three or more cards, the ace, king, or queen on
 *   top; with fewer, the ace or the king and queen.
 * - `ThreeOfTopFive`: three of the ace, king, queen, jack, and ten, or two of
 *   the top three.
 * - `TwoOfTopThree`: two of the ace, king, and queen.
 */
export enum HonorRequirement {
  None = "none",
  ThirdRoundStopper = "third_round_stopper",
  ThreeOfTopFive = "three_of_top_five",
  TwoOfTopThree = "two_of_top_three",
}

/**
 * What the auction publicly showed about one seat's original thirteen cards:
 * a range of high-card points, a length range and honor requirement per suit,
 * and whether the hand is balanced.
 *
 * The robot defenders treat these as facts when they imagine layouts, so they
 * must come from the auction alone, never from the actual hand.
 */
export interface SeatKnowledge {
  readonly highCardPoints: Range;
  /** Indexed by `Suit`. */
  readonly lengths: readonly Range[];
  /** Indexed by `Suit`. */
  readonly honors: readonly HonorRequirement[];
  /**
   * At most one doubleton. The 2 to 5 cards per suit a balanced hand holds
   * are already in `lengths`.
   */
  readonly isBalanced: boolean;
}

export const NO_KNOWLEDGE: SeatKnowledge = {
  highCardPoints: [0, 37],
  lengths: [
    [0, 13],
    [0, 13],
    [0, 13],
    [0, 13],
  ],
  honors: [
    HonorRequirement.None,
    HonorRequirement.None,
    HonorRequirement.None,
    HonorRequirement.None,
  ],
  isBalanced: false,
};
