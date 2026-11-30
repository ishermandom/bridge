// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// What the bidding robot reports about an auction, in this app's own terms.

/** An inclusive range, `[minimum, maximum]`. */
export type Range = readonly [number, number];

/**
 * What the auction publicly showed about one seat's original thirteen cards:
 * a range of high-card points, and a length range per suit.
 *
 * The robot defenders treat these as facts when they imagine layouts, so they
 * must come from the auction alone, never from the actual hand.
 */
export interface SeatKnowledge {
  readonly highCardPoints: Range;
  /** Indexed by `Suit`. */
  readonly lengths: readonly Range[];
}

export const NO_KNOWLEDGE: SeatKnowledge = {
  highCardPoints: [0, 37],
  lengths: [
    [0, 13],
    [0, 13],
    [0, 13],
    [0, 13],
  ],
};
