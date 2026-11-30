// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// Dealing a board, having the robot bid all four hands, and turning the table
// so whoever declares sits South, the player's seat.

import type { Bidder } from "../bidder/bidder";
import { SeatKnowledge } from "../bidder/types";
import {
  AuctionCall,
  Contract,
  Vulnerability,
  finalContract,
} from "../model/auction";
import { Deal, SEATS, Seat, randomDeal } from "../model/cards";
import { derivedDealId, seededRandom } from "./seeds";

export interface Board {
  /** The id this board was dealt from; see seeds.ts. */
  readonly id: string;
  /** Rotated so that `contract.declarer` is South. */
  readonly deal: Deal;
  readonly dealer: Seat;
  readonly vulnerability: Vulnerability;
  readonly auction: readonly AuctionCall[];
  readonly contract: Contract;
  /** What the auction showed about each seat, indexed by seat. */
  readonly knowledge: readonly SeatKnowledge[];
}

const VULNERABILITIES = [
  Vulnerability.None,
  Vulnerability.NorthSouth,
  Vulnerability.EastWest,
  Vulnerability.Both,
];

/** Deals tried before giving up; passed-out deals are dealt again. */
const MAXIMUM_DEALS = 30;

/** The hands, dealer, and vulnerability that a deal id names. */
export function dealFor(id: string): {
  readonly deal: Deal;
  readonly dealer: Seat;
  readonly vulnerability: Vulnerability;
} {
  const random = seededRandom(`${id}/deal`);
  const deal = randomDeal(random);
  const dealer = SEATS[Math.floor(random() * 4)];
  const vulnerability = VULNERABILITIES[Math.floor(random() * 4)];
  return { deal, dealer, vulnerability };
}

/**
 * The board for deal id `id`, ready for the player to declare. A passed-out
 * deal moves on to the next derived id, and the board carries the id it was
 * actually dealt from, so the same `id` always ends on the same board.
 */
export async function dealBoard(
  bidder: Pick<Bidder, "bid">,
  id: string,
): Promise<Board> {
  for (let attempt = 0; attempt < MAXIMUM_DEALS; attempt++) {
    const boardId = attempt === 0 ? id : derivedDealId(id, attempt);
    const { deal, dealer, vulnerability } = dealFor(boardId);
    const { calls, knowledge } = await bidder.bid(deal, dealer, vulnerability);
    const contract = finalContract(calls);
    if (contract === undefined) {
      continue;
    }
    return rotatedToSouth({
      id: boardId,
      deal,
      dealer,
      vulnerability,
      auction: calls,
      contract,
      knowledge,
    });
  }
  throw new Error(
    `All of ${MAXIMUM_DEALS} deals from id ${id} were passed out`,
  );
}

/** The same board with every seat turned so the declarer is South. */
export function rotatedToSouth(board: Board): Board {
  const turns = (Seat.South - board.contract.declarer + 4) % 4;
  const turned = (seat: Seat): Seat => (seat + turns) % 4;
  const fromTurned = (seat: Seat): Seat => (seat - turns + 4) % 4;

  const isQuarterTurn = turns % 2 === 1;
  const vulnerability =
    isQuarterTurn && board.vulnerability === Vulnerability.NorthSouth
      ? Vulnerability.EastWest
      : isQuarterTurn && board.vulnerability === Vulnerability.EastWest
        ? Vulnerability.NorthSouth
        : board.vulnerability;

  return {
    id: board.id,
    deal: SEATS.map((seat) => board.deal[fromTurned(seat)]),
    dealer: turned(board.dealer),
    vulnerability,
    auction: board.auction.map((entry) => ({
      ...entry,
      seat: turned(entry.seat),
    })),
    contract: { ...board.contract, declarer: turned(board.contract.declarer) },
    knowledge: SEATS.map((seat) => board.knowledge[fromTurned(seat)]),
  };
}
