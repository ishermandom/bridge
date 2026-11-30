// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// A measure of the robot defenders: how many tricks they give away.
//
// Each deal is bid by the site's own bidder (under Pyodide, in Node) and
// turned so South declares, just as on the site. A double-dummy declarer then
// plays against the robot defenders, so every trick declarer takes beyond the
// double-dummy result at the start is one the defense gave away. The average
// over many deals is the robots' error rate, in tricks per deal.
//
// It runs as a vitest file so it can share the site's code and Vite's bundling
// of the Python sources, but it is slow, about 15 seconds a deal on one core,
// so it is skipped unless asked for:
//
// ```sh
// DEFENSE_CHECK=1 DEFENSE_DEALS=40 DEFENSE_FIRST=0 \
//   DEFENSE_OUTPUT=/tmp/defense.jsonl npx vitest run tools/defenseCheck.test.ts
// ```
//
// `DEFENSE_FIRST` picks the first deal, so several ranges can run side by
// side. `DEFENSE_KNOWLEDGE=none` hides the auction from the defenders, to
// measure what it is worth. Each deal's result is appended to
// `DEFENSE_OUTPUT` as one JSON line, listing the trick at which each robot
// card that gave tricks away was played (trick 1's first card is the opening
// lead).

import { appendFileSync } from "node:fs";
import { loadPyodide } from "pyodide";
import { expect, it } from "vitest";
import { BiddingResult, parseBidDealResponse } from "../src/bidder/bidder";
import { NO_KNOWLEDGE, SeatKnowledge } from "../src/bidder/types";
import { Vulnerability } from "../src/model/auction";
import {
  Deal,
  SEATS,
  Seat,
  handToPbn,
  isNorthSouth,
  seatLetter,
} from "../src/model/cards";
import {
  Play,
  declarerTricks,
  isComplete,
  nextToPlay,
  tricksRemaining,
  withCardPlayed,
} from "../src/model/play";
import { dealBoard } from "../src/game/boards";
import { seededRandom } from "../src/game/seeds";
import { chooseDefenderCard } from "../src/robots/defender";
import { DoubleDummySolver } from "../src/solver/doubleDummy";
import { actualPosition } from "../src/solver/positions";
import { Solver } from "../src/solver/types";

/** The vendored bidder's sources, keyed by path, bundled as raw text. */
const PYTHON_SOURCES = import.meta.glob(
  [
    "../third_party/saycbridge/src/**/*.py",
    "!**/tests/**",
    "!**/*_unittest.py",
  ],
  { query: "?raw", import: "default", eager: true },
) as Record<string, string>;

const SOURCE_PREFIX = "../third_party/saycbridge/src/";
const PYTHON_ROOT = "/bidder";

const isRequested = process.env.DEFENSE_CHECK !== undefined;
const dealCount = Number(process.env.DEFENSE_DEALS ?? "40");
const firstDeal = Number(process.env.DEFENSE_FIRST ?? "0");
const hidesAuction = process.env.DEFENSE_KNOWLEDGE === "none";
const outputPath = process.env.DEFENSE_OUTPUT;

/** The site's bidder, run in this process instead of a Web Worker. */
async function loadBidder(): Promise<{
  bid: (
    deal: Deal,
    dealer: Seat,
    vulnerability: Vulnerability,
  ) => Promise<BiddingResult>;
}> {
  const pyodide = await loadPyodide();
  for (const [path, source] of Object.entries(PYTHON_SOURCES)) {
    const target = `${PYTHON_ROOT}/${path.slice(SOURCE_PREFIX.length)}`;
    pyodide.FS.mkdirTree(target.slice(0, target.lastIndexOf("/")));
    pyodide.FS.writeFile(target, source);
  }
  pyodide.runPython(
    [
      "import logging, sys",
      "logging.disable(logging.WARNING)",
      `sys.path.insert(0, ${JSON.stringify(PYTHON_ROOT)})`,
    ].join("\n"),
  );
  const entry = pyodide.pyimport("browser_entry");
  return {
    bid: async (deal, dealer, vulnerability) => {
      const request = JSON.stringify({
        dealer: seatLetter(dealer),
        vulnerability,
        hands: Object.fromEntries(
          SEATS.map((seat) => [seatLetter(seat), handToPbn(deal[seat])]),
        ),
      });
      return parseBidDealResponse(entry.bid_deal(request) as string);
    },
  };
}

/** The declaring side's best card in the actual position, double dummy. */
async function doubleDummyCard(play: Play, solver: Solver) {
  const results = await solver.solve(actualPosition(play));
  return results.reduce((best, result) =>
    result.tricks > best.tricks ? result : best,
  ).card;
}

/**
 * The tricks declarer takes in all with double-dummy play by everyone from
 * here: those already won, and the double-dummy count of the rest.
 */
async function doubleDummyTotal(play: Play, solver: Solver) {
  if (isComplete(play)) {
    return declarerTricks(play);
  }
  const results = await solver.solve(actualPosition(play));
  const moverBest = Math.max(...results.map((result) => result.tricks));
  const mover = nextToPlay(play) as Seat;
  const isDeclaringSide =
    isNorthSouth(mover) === isNorthSouth(play.contract.declarer);
  const declarerFromHere = isDeclaringSide
    ? moverBest
    : tricksRemaining(play) - moverBest;
  return declarerTricks(play) + declarerFromHere;
}

it.skipIf(!isRequested)(
  "measures the tricks the robot defenders give away",
  { timeout: 24 * 60 * 60 * 1000 },
  async () => {
    const doubleDummy = await DoubleDummySolver.create();
    const solver: Solver = {
      solve: async (position) => doubleDummy.solve(position),
      solveAll: async (positions) =>
        positions.map((position) => doubleDummy.solve(position)),
      table: async (deal) => doubleDummy.table(deal),
    };
    const bidder = await loadBidder();

    let tricksGiven = 0;
    for (let index = firstDeal; index < firstDeal + dealCount; index++) {
      const board = await dealBoard(bidder, `DEFENSE${index}`);
      const knowledge: readonly SeatKnowledge[] = hidesAuction
        ? SEATS.map(() => NO_KNOWLEDGE)
        : board.knowledge;
      const declarer = board.contract.declarer;
      const table = await solver.table(board.deal);
      const doubleDummyTricks = table[board.contract.strain][declarer];

      let play: Play = {
        deal: board.deal,
        contract: board.contract,
        plays: [],
      };
      // Declarer's double-dummy cards never change the total, so each rise in
      // it is the robot card just played giving tricks away.
      let total = doubleDummyTricks;
      const costlyTricks: number[] = [];
      while (!isComplete(play)) {
        const seat = nextToPlay(play) as Seat;
        const isDeclaringSide = isNorthSouth(seat) === isNorthSouth(declarer);
        if (isDeclaringSide) {
          play = withCardPlayed(play, await doubleDummyCard(play, solver));
          continue;
        }
        const card = await chooseDefenderCard(
          play,
          knowledge,
          solver,
          seededRandom(`${board.id}/defense/${play.plays.length}`),
        );
        const trickNumber = Math.floor(play.plays.length / 4) + 1;
        play = withCardPlayed(play, card);
        const newTotal = await doubleDummyTotal(play, solver);
        for (let trick = total; trick < newTotal; trick++) {
          costlyTricks.push(trickNumber);
        }
        total = newTotal;
      }

      const given = declarerTricks(play) - doubleDummyTricks;
      // A double-dummy declarer never takes fewer than the double-dummy count.
      expect(given).toBeGreaterThanOrEqual(0);
      tricksGiven += given;
      const record = {
        id: board.id,
        contract: `${board.contract.level}${"SHDCN"[board.contract.strain]}`,
        doubleDummyTricks,
        declarerTricks: declarerTricks(play),
        given,
        costlyTricks,
      };
      console.log(JSON.stringify(record));
      if (outputPath !== undefined) {
        appendFileSync(outputPath, `${JSON.stringify(record)}\n`);
      }
    }
    console.log(
      `${dealCount} deals: the robots gave away ${tricksGiven} tricks, ` +
        `${(tricksGiven / dealCount).toFixed(3)} a deal`,
    );
  },
);
