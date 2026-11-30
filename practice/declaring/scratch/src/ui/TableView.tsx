// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// The table from the declarer's chair: dummy across, the defenders to either
// side, and the trick in the middle.

import { Card, Hand, SEAT_NAMES, Seat } from "../model/cards";
import { PlayedCard } from "../model/play";
import { CardFace } from "./CardFace";
import { HandView } from "./HandView";

interface TableViewProps {
  readonly hands: readonly Hand[];
  /** Which seats' cards are shown face up, indexed by seat. */
  readonly faceUp: readonly boolean[];
  /** The cards shown in the middle: the trick in progress, or the last one. */
  readonly trick: readonly PlayedCard[];
  /** The winner of `trick` once it is complete. */
  readonly trickWinner: Seat | undefined;
  readonly toMove: Seat | undefined;
  readonly playable: readonly Card[];
  readonly onPlay: (card: Card) => void;
  /** A line shown in the middle, such as "West is thinking…". */
  readonly status: string | undefined;
}

export function TableView({
  hands,
  faceUp,
  trick,
  trickWinner,
  toMove,
  playable,
  onPlay,
  status,
}: TableViewProps) {
  const handAt = (seat: Seat, layout: "row" | "column") => (
    <div className={`seat seat-${SEAT_NAMES[seat].toLowerCase()}`}>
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
      />
    </div>
  );

  return (
    <div className="table">
      {handAt(Seat.North, "row")}
      {handAt(Seat.West, "column")}
      <div className="trick-area">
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
        {status && <div className="trick-status">{status}</div>}
      </div>
      {handAt(Seat.East, "column")}
      {handAt(Seat.South, "row")}
    </div>
  );
}
