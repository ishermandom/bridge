// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// The questions the app asks the double-dummy solver, and its answers.

import { Strain } from "../model/auction";
import { Card, Deal, Seat } from "../model/cards";

/** A position mid-play, as the solver takes it. */
export interface SolverPosition {
  readonly trump: Strain;
  /** The seat that led, or is about to lead, the trick in progress. */
  readonly leader: Seat;
  /** Cards already played to the trick in progress, in order: none to three. */
  readonly trickSoFar: readonly Card[];
  /** Each seat's unplayed cards, not counting `trickSoFar`. */
  readonly hands: Deal;
}

/**
 * One legal card for the player to move, and the tricks that player's side
 * takes from here with best play by everyone afterward, counting the trick in
 * progress.
 */
export interface CardResult {
  readonly card: Card;
  readonly tricks: number;
}

/**
 * Double-dummy tricks for each declarer and strain: `table[strain][seat]` is
 * what `seat` takes as declarer in `strain`, with the opponent on its left on
 * lead.
 */
export type DoubleDummyTable = readonly (readonly number[])[];

export type SolverRequest =
  | {
      readonly id: number;
      readonly kind: "solve";
      readonly position: SolverPosition;
    }
  | { readonly id: number; readonly kind: "table"; readonly deal: Deal };

export type SolverResponse =
  | {
      readonly id: number;
      readonly kind: "solve";
      readonly results: readonly CardResult[];
    }
  | {
      readonly id: number;
      readonly kind: "table";
      readonly table: DoubleDummyTable;
    }
  | { readonly id: number; readonly kind: "error"; readonly message: string };

/**
 * Anything that answers solver questions: the worker pool in the page, or a
 * single in-process solver in tests.
 */
export interface Solver {
  solve(position: SolverPosition): Promise<CardResult[]>;
  solveAll(positions: readonly SolverPosition[]): Promise<CardResult[][]>;
  table(deal: Deal): Promise<DoubleDummyTable>;
}
