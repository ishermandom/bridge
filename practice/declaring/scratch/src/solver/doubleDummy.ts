// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// A typed wrapper over the WebAssembly build of Bo Haglund's double-dummy
// solver (see dds/build.sh). It owns one solver context, so each instance
// belongs to a single thread; the app runs one per worker.
//
// The solver's C interface takes structs by pointer, so this module lays each
// struct out by hand in the module's memory. The layouts mirror
// `dds_c_data_types.h`: every field is a 4-byte integer.

import createDdsModule from "../generated/dds/dds.mjs";
import { Card, Deal, SEATS, SUITS, ranksOf } from "../model/cards";
import { CardResult, DoubleDummyTable, SolverPosition } from "./types";

interface DdsModule {
  HEAP32: Int32Array;
  HEAPU32: Uint32Array;
  _malloc(bytes: number): number;
  _free(pointer: number): void;
  _dds_c_create_solvercontext(
    transpositionTableKind: number,
    defaultMegabytes: number,
    maximumMegabytes: number,
  ): number;
  _dds_c_solve_board(
    context: number,
    dealPointer: number,
    target: number,
    solutions: number,
    mode: number,
    resultPointer: number,
  ): number;
  _dds_c_calc_dd_table(
    context: number,
    tableDealPointer: number,
    tableResultPointer: number,
  ): number;
}

/** The solver's success code, `RETURN_NO_FAULT`. */
const RETURN_NO_FAULT = 1;

// Struct sizes in 4-byte words.
/** `Deal`: trump, first, three trick suits, three trick ranks, 4×4 holdings. */
const DEAL_WORDS = 2 + 3 + 3 + 16;
/** `FutureTricks`: nodes, cards, then suit, rank, equals, score per card. */
const FUTURE_TRICKS_WORDS = 2 + 4 * 13;
const TABLE_DEAL_WORDS = 16;
const TABLE_RESULTS_WORDS = 5 * 4;

/** Ask for every legal card's score rather than just the best card's. */
const SOLUTIONS_ALL_CARDS = 3;
/** Search even when only one card is legal, so every answer has a score. */
const MODE_ALWAYS_SEARCH = 1;
/** Ask for the exact maximum rather than whether some target is reachable. */
const TARGET_MAXIMUM = -1;

/** The large transposition table, at a size that suits a browser tab. */
const TRANSPOSITION_TABLE_LARGE = 1;
const TRANSPOSITION_TABLE_DEFAULT_MEGABYTES = 64;
const TRANSPOSITION_TABLE_MAXIMUM_MEGABYTES = 160;

export class DoubleDummySolver {
  private constructor(
    private readonly dds: DdsModule,
    private readonly context: number,
    private readonly dealPointer: number,
    private readonly futureTricksPointer: number,
    private readonly tableDealPointer: number,
    private readonly tableResultsPointer: number,
  ) {}

  static async create(): Promise<DoubleDummySolver> {
    const dds = (await createDdsModule()) as DdsModule;
    const context = dds._dds_c_create_solvercontext(
      TRANSPOSITION_TABLE_LARGE,
      TRANSPOSITION_TABLE_DEFAULT_MEGABYTES,
      TRANSPOSITION_TABLE_MAXIMUM_MEGABYTES,
    );
    if (context === 0) {
      throw new Error("The double-dummy solver failed to create a context");
    }
    return new DoubleDummySolver(
      dds,
      context,
      dds._malloc(DEAL_WORDS * 4),
      dds._malloc(FUTURE_TRICKS_WORDS * 4),
      dds._malloc(TABLE_DEAL_WORDS * 4),
      dds._malloc(TABLE_RESULTS_WORDS * 4),
    );
  }

  /** Every legal card for the player to move, with its trick count. */
  solve(position: SolverPosition): CardResult[] {
    // The heap views must be read after any call that may grow memory.
    let words = this.dds.HEAP32;
    const deal = this.dealPointer >> 2;
    words[deal] = position.trump;
    words[deal + 1] = position.leader;
    for (let i = 0; i < 3; i++) {
      const played = position.trickSoFar[i];
      words[deal + 2 + i] = played?.suit ?? 0;
      words[deal + 5 + i] = played?.rank ?? 0;
    }
    this.writeHoldings(deal + 8, position.hands);

    const status = this.dds._dds_c_solve_board(
      this.context,
      this.dealPointer,
      TARGET_MAXIMUM,
      SOLUTIONS_ALL_CARDS,
      MODE_ALWAYS_SEARCH,
      this.futureTricksPointer,
    );
    if (status !== RETURN_NO_FAULT) {
      throw new Error(
        `The double-dummy solver failed with code ${status} on ` +
          JSON.stringify(position),
      );
    }

    words = this.dds.HEAP32;
    const future = this.futureTricksPointer >> 2;
    const cardCount = words[future + 1];
    const results: CardResult[] = [];
    for (let i = 0; i < cardCount; i++) {
      const suit = words[future + 2 + i];
      const rank = words[future + 15 + i];
      const equals = words[future + 28 + i];
      const tricks = words[future + 41 + i];
      // The solver reports one card per group of equivalent cards; `equals`
      // holds the group's other ranks, which score the same.
      const ranks = [rank, ...ranksOf(equals)];
      for (const groupRank of ranks) {
        const card: Card = { suit, rank: groupRank };
        results.push({ card, tricks });
      }
    }
    return results;
  }

  /** Tricks for every declarer and strain, from the full deal. */
  table(deal: Deal): DoubleDummyTable {
    this.writeHoldings(this.tableDealPointer >> 2, deal);
    const status = this.dds._dds_c_calc_dd_table(
      this.context,
      this.tableDealPointer,
      this.tableResultsPointer,
    );
    if (status !== RETURN_NO_FAULT) {
      throw new Error(
        `The double-dummy table failed with code ${status} on ` +
          JSON.stringify(deal),
      );
    }
    const words = this.dds.HEAP32;
    const results = this.tableResultsPointer >> 2;
    return [0, 1, 2, 3, 4].map((strain) =>
      SEATS.map((seat) => words[results + strain * 4 + seat]),
    );
  }

  private writeHoldings(wordOffset: number, hands: Deal): void {
    const words = this.dds.HEAPU32;
    for (const seat of SEATS) {
      for (const suit of SUITS) {
        words[wordOffset + seat * 4 + suit] = hands[seat][suit];
      }
    }
  }
}
