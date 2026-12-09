// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// The after-hand review: what best play would have made, the contracts each
// seat makes double dummy, and a trick-by-trick record marking every card that cost
// a trick. Pointing at such a card names one that would have done better, on a
// line under the record, and clicking or tapping it opens a replay on the table
// of best play from there.

import { useState } from "react";
import { STRAIN_SYMBOLS, Strain } from "../model/auction";
import {
  SEAT_NAMES,
  SUIT_GLYPHS,
  Seat,
  areSameSide,
  rankCharacter,
} from "../model/cards";
import { Play, tricksOf } from "../model/play";
import { HandReview, PlayVerdict } from "../game/analysis";
import { CardText } from "./CardFace";
import { ContractText } from "./ContractText";

interface ReviewPanelProps {
  readonly play: Play;
  /** Undefined while the solver is still working through the hand. */
  readonly review: HandReview | undefined;
  /** The index among the hand's plays of the card being replayed, if any. */
  readonly replayedIndex: number | undefined;
  /** Opens the replay for the card at `playIndex` among the hand's plays. */
  readonly onShowWhy: (playIndex: number) => void;
}

const TABLE_STRAINS = [
  Strain.NoTrump,
  Strain.Spades,
  Strain.Hearts,
  Strain.Diamonds,
  Strain.Clubs,
];
const TABLE_SEATS = [Seat.North, Seat.South, Seat.East, Seat.West];
const TRICK_COLUMNS = [Seat.West, Seat.North, Seat.East, Seat.South];

export function ReviewPanel({
  play,
  review,
  replayedIndex,
  onShowWhy,
}: ReviewPanelProps) {
  const [focused, setFocused] = useState<PlayVerdict>();
  if (review === undefined) {
    return <p className="muted">Analyzing the hand double dummy…</p>;
  }
  const declarer = play.contract.declarer;
  const yourCost = sumCost(review.verdicts, (seat) =>
    areSameSide(seat, declarer),
  );
  const defenseCost = sumCost(
    review.verdicts,
    (seat) => !areSameSide(seat, declarer),
  );
  const tricks = tricksOf(play);

  return (
    <div className="review">
      <p>
        Double dummy, <ContractText contract={play.contract} />{" "}
        <strong>
          {doubleDummyResult(review.doubleDummyTricks, play.contract.level + 6)}
        </strong>
        : {plural(review.doubleDummyTricks, "trick")}.{" "}
        {yourCost === 0
          ? "You never cost a trick."
          : `Your plays cost ${plural(yourCost, "trick")} in all.`}{" "}
        {defenseCost > 0 &&
          `The defense gave back ${plural(defenseCost, "trick")}.`}
      </p>

      <table className="dd-table">
        <caption>Makeable contracts</caption>
        <thead>
          <tr>
            <th />
            {TABLE_STRAINS.map((strain) => (
              <th key={strain} className={strainClass(strain)}>
                {STRAIN_SYMBOLS[strain]}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {TABLE_SEATS.map((seat) => (
            <tr key={seat}>
              <th>{SEAT_NAMES[seat][0]}</th>
              {TABLE_STRAINS.map((strain) => {
                const tricks = review.table[strain][seat];
                const isThisContract =
                  strain === play.contract.strain && seat === declarer;
                // A hand record's notation: the highest level that makes, or a
                // dash when the seat can't take even seven tricks.
                return (
                  <td
                    key={strain}
                    className={isThisContract ? "dd-contract" : undefined}
                    title={`${SEAT_NAMES[seat]} takes ${plural(tricks, "trick")}`}
                  >
                    {tricks >= 7 ? (
                      tricks - 6
                    ) : (
                      <span className="muted">–</span>
                    )}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>

      <table
        className="trick-record"
        onMouseLeave={() => setFocused(undefined)}
      >
        <thead>
          <tr>
            <th>#</th>
            {TRICK_COLUMNS.map((seat) => (
              <th key={seat}>{SEAT_NAMES[seat][0]}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {tricks.map((trick, trickIndex) => (
            <tr key={trickIndex}>
              <td className="muted">{trickIndex + 1}</td>
              {TRICK_COLUMNS.map((seat) => {
                const position = trick.cards.findIndex(
                  (played) => played.seat === seat,
                );
                if (position < 0) {
                  return <td key={seat} />;
                }
                const playIndex = trickIndex * 4 + position;
                const verdict = review.verdicts[playIndex];
                const isCostly = verdict.cost > 0;
                const isReplayed = replayedIndex === playIndex;
                const classes = [
                  position === 0 ? "led" : "",
                  trick.winner === seat ? "won" : "",
                  isCostly ? "costly" : "",
                  verdict === focused || isReplayed ? "focused" : "",
                ].join(" ");
                const focus = () => setFocused(isCostly ? verdict : undefined);
                return (
                  <td
                    key={seat}
                    className={classes}
                    onMouseEnter={focus}
                    onClick={isCostly ? () => onShowWhy(playIndex) : undefined}
                  >
                    <CardText card={verdict.card} />
                    {verdict.cost > 0 && (
                      <span className="cost">−{verdict.cost}</span>
                    )}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <p className="cost-meaning">
        {focused === undefined ? (
          <span className="muted">
            Underlined: led. Ringed in gold: won the trick. Red: cost its side
            tricks against best play; point at one to see a better card, and
            click or tap it to see why.
          </span>
        ) : (
          costExplanation(focused)
        )}
      </p>
    </div>
  );
}

function sumCost(
  verdicts: readonly PlayVerdict[],
  isCounted: (seat: Seat) => boolean,
): number {
  return verdicts
    .filter((verdict) => isCounted(verdict.seat))
    .reduce((total, verdict) => total + verdict.cost, 0);
}

/** What a costly card cost, and a card that would have done better. */
function costExplanation(verdict: PlayVerdict): string {
  const played =
    SUIT_GLYPHS[verdict.card.suit] + rankCharacter(verdict.card.rank);
  const cost = `${SEAT_NAMES[verdict.seat]}'s ${played} cost ${plural(verdict.cost, "trick")}`;
  if (verdict.betterCard === undefined) {
    return `${cost}.`;
  }
  const better = verdict.betterCard;
  return `${cost}; ${SUIT_GLYPHS[better.suit] + rankCharacter(better.rank)} was better.`;
}

function strainClass(strain: Strain): string {
  return `suit-${["S", "H", "D", "C", "N"][strain]}`;
}

/** How a contract fares, such as "makes with 1 overtrick" or "goes down 2". */
function doubleDummyResult(tricks: number, needed: number): string {
  if (tricks === needed) return "makes exactly";
  if (tricks > needed) {
    return `makes with ${plural(tricks - needed, "overtrick")}`;
  }
  return `goes down ${needed - tricks}`;
}

function plural(count: number, noun: string): string {
  return `${count} ${noun}${count === 1 ? "" : "s"}`;
}
