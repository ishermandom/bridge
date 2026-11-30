// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// Dealing a board, having the robot bid all four hands, and turning the table
// so whoever declares sits South, the player's seat.

import { Bidder } from "../bidder/bidder";
import { SeatKnowledge } from "../bidder/types";
import {
  AuctionCall,
  Contract,
  Vulnerability,
  finalContract,
} from "../model/auction";
import { Deal, SEATS, Seat, randomDeal } from "../model/cards";

export interface Board {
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

/** A new board with a contract, ready for the player to declare. */
export async function dealBoard(
  bidder: Bidder,
  random: () => number,
): Promise<Board> {
  for (let attempt = 0; attempt < MAXIMUM_DEALS; attempt++) {
    const deal = randomDeal(random);
    const dealer = SEATS[Math.floor(random() * 4)];
    const vulnerability = VULNERABILITIES[Math.floor(random() * 4)];
    const { calls, knowledge } = await bidder.bid(deal, dealer, vulnerability);
    const contract = finalContract(calls);
    if (contract === undefined) {
      continue;
    }
    return rotatedToSouth({
      deal,
      dealer,
      vulnerability,
      auction: calls,
      contract,
      knowledge,
    });
  }
  throw new Error(`All of ${MAXIMUM_DEALS} deals in a row were passed out`);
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
