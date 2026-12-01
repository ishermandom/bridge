// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// The table from the declarer's chair: dummy across, the defenders to either
// side, the trick in the middle, and the last trick in a corner.

import type { ReactNode } from "react";
import { Strain } from "../model/auction";
import {
  Card,
  Hand,
  SEAT_NAMES,
  SUITS,
  Seat,
  Suit,
  suitLength,
} from "../model/cards";
import { PlayedCard } from "../model/play";
import { CardFace, CardText } from "./CardFace";
import { HandView } from "./HandView";

interface TableViewProps {
  readonly hands: readonly Hand[];
  /** The contract's strain, whose trumps go first in every hand. */
  readonly strain: Strain;
  /** Which seats' cards are shown face up, indexed by seat. */
  readonly faceUp: readonly boolean[];
  /**
   * During a replay of best play, its controls, shown in a strip along the
   * table's foot; undefined while the table shows the hand itself.
   */
  readonly replayControls: ReactNode | undefined;
  /** The cards shown in the middle: the trick in progress, or the last one. */
  readonly trick: readonly PlayedCard[];
  /** The winner of `trick` once it is complete. */
  readonly trickWinner: Seat | undefined;
  /** The trick before the one in the middle, once there is one. */
  readonly previousTrick: readonly PlayedCard[];
  readonly previousTrickWinner: Seat | undefined;
  readonly toMove: Seat | undefined;
  readonly playable: readonly Card[];
  readonly onPlay: (card: Card) => void;
  /** A line shown in the middle, such as "West is thinking…". */
  readonly status: string | undefined;
}

/** The last trick's seats in reading order; the stylesheet places each one
 * where its seat sits at the table. */
const LAST_TRICK_SEATS = [Seat.North, Seat.West, Seat.East, Seat.South];

/** The suits from left to right: trumps first, then the rest as usual. */
function suitOrderFor(strain: Strain): readonly Suit[] {
  if (strain === Strain.NoTrump) {
    return SUITS;
  }
  const trumps = strain as number as Suit;
  return [trumps, ...SUITS.filter((suit) => suit !== trumps)];
}

export function TableView({
  hands,
  strain,
  faceUp,
  replayControls,
  trick,
  trickWinner,
  previousTrick,
  previousTrickWinner,
  toMove,
  playable,
  onPlay,
  status,
}: TableViewProps) {
  const suitOrder = suitOrderFor(strain);
  // Each suit's place in the two rows is as wide as the longer face-up
  // holding, so the suits line up across the table. Dummy counts only once
  // it's face up, or the gaps would show its shape early.
  const faceUpRows = [Seat.North, Seat.South].filter((seat) => faceUp[seat]);
  const suitSlots = SUITS.map((suit) =>
    Math.max(0, ...faceUpRows.map((seat) => suitLength(hands[seat][suit]))),
  );
  const handAt = (seat: Seat, layout: "row" | "column") => {
    const isPlayersTurn = toMove === seat && playable.length > 0;
    return (
      <div
        className={`seat seat-${SEAT_NAMES[seat].toLowerCase()} ${
          isPlayersTurn ? "seat-active" : ""
        }`}
      >
        <div className={`seat-label ${toMove === seat ? "to-move" : ""}`}>
          {SEAT_NAMES[seat]}
          {seat === Seat.North ? " (dummy)" : ""}
          {seat === Seat.South ? " (you)" : ""}
        </div>
        <HandView
          hand={hands[seat]}
          isFaceUp={faceUp[seat]}
          playable={toMove === seat ? playable : []}
          onPlay={onPlay}
          layout={layout}
          suitOrder={suitOrder}
          suitSlots={suitSlots}
        />
      </div>
    );
  };

  return (
    <div className={`table ${replayControls ? "table-replay" : ""}`}>
      {handAt(Seat.North, "row")}
      {handAt(Seat.West, "column")}
      <div className="trick-area">
        <div className="trick">
          {trick.map(({ seat, card }) => (
            <div
              key={`${seat}`}
              className={`trick-card trick-${SEAT_NAMES[seat].toLowerCase()}`}
            >
              <CardFace
                card={card}
                highlight={trickWinner === seat ? "winner" : undefined}
              />
            </div>
          ))}
        </div>
        {status && <div className="trick-status">{status}</div>}
      </div>
      {handAt(Seat.East, "column")}
      {handAt(Seat.South, "row")}
      {previousTrick.length === 4 && (
        <div className="last-trick" aria-label="Last trick">
          <div className="last-trick-label">Last trick</div>
          {LAST_TRICK_SEATS.map((seat) => {
            const played = previousTrick.find((entry) => entry.seat === seat);
            const seatName = SEAT_NAMES[seat];
            return (
              <div
                key={seat}
                title={seatName}
                className={`last-trick-card last-trick-${seatName.toLowerCase()} ${
                  previousTrickWinner === seat ? "won" : ""
                } ${previousTrick[0].seat === seat ? "led" : ""}`}
              >
                {played && <CardText card={played.card} />}
              </div>
            );
          })}
        </div>
      )}
      {replayControls && <div className="replay-strip">{replayControls}</div>}
    </div>
  );
}
