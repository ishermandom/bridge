// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// Turning a play in progress into the position the solver takes.

import { Deal } from "../model/cards";
import {
  Play,
  currentTrickCards,
  nextToPlay,
  remainingHands,
} from "../model/play";
import { SolverPosition } from "./types";

/**
 * The position reached by `play`, with each seat's unplayed cards taken from
 * `hands` rather than the real deal. The robots pass a sampled layout here;
 * `actualPosition` passes the real one.
 */
export function positionWithHands(play: Play, hands: Deal): SolverPosition {
  const trick = currentTrickCards(play);
  const leader = trick.length > 0 ? trick[0].seat : nextToPlay(play);
  if (leader === undefined) {
    throw new Error("No position to solve: all 52 cards are played");
  }
  return {
    trump: play.contract.strain,
    leader,
    trickSoFar: trick.map((played) => played.card),
    hands,
  };
}

/** The real position reached by `play`. */
export function actualPosition(play: Play): SolverPosition {
  return positionWithHands(play, remainingHands(play));
}
