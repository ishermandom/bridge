// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// One hand at the table: face up as a row of cards grouped by suit, face down
// as a stack of backs, or, for a defender shown after play, as a compact hand
// diagram with one line of ranks per suit. Suits come in the table's order,
// trumps first.

import type { CSSProperties } from "react";
import {
  Card,
  Hand,
  SUIT_GLYPHS,
  Suit,
  cardCount,
  rankLabel,
  ranksOf,
  sameCard,
  suitLetter,
} from "../model/cards";
import { CardBack, CardFace } from "./CardFace";

interface HandViewProps {
  readonly hand: Hand;
  readonly isFaceUp: boolean;
  /** The cards that may be played now; empty when it isn't this hand's turn. */
  readonly playable: readonly Card[];
  readonly onPlay: (card: Card) => void;
  /** Rows for the players' hands; columns for the defenders' at the sides. */
  readonly layout: "row" | "column";
  /** The suits from left to right, or top to bottom. */
  readonly suitOrder: readonly Suit[];
  /**
   * For a face-up row, how many cards wide each suit's place is, indexed by
   * suit. Both rows get the same widths, so dummy's spades sit above the
   * declarer's and a void shows as a gap. Zero leaves the suit out.
   */
  readonly suitSlots: readonly number[];
}

export function HandView({
  hand,
  isFaceUp,
  playable,
  onPlay,
  layout,
  suitOrder,
  suitSlots,
}: HandViewProps) {
  if (!isFaceUp) {
    return (
      <div className={`hand hand-${layout} hand-hidden`}>
        {Array.from({ length: cardCount(hand) }, (_, index) => (
          <CardBack key={index} />
        ))}
      </div>
    );
  }
  if (layout === "column") {
    // The defenders' hands are only ever shown face up once play is over, so
    // nothing in them is playable.
    return (
      <div className="hand hand-diagram">
        {suitOrder.map((suit) => (
          <div className="hand-diagram-row" key={suit}>
            <span className={`hand-diagram-glyph suit-${suitLetter(suit)}`}>
              {SUIT_GLYPHS[suit]}
            </span>
            <span className={`suit-${suitLetter(suit)}`}>
              {hand[suit] === 0
                ? "—"
                : ranksOf(hand[suit]).map(rankLabel).join(" ")}
            </span>
          </div>
        ))}
      </div>
    );
  }
  // The stylesheet narrows the overlap between cards when the slots would
  // otherwise overflow the table, and needs their totals to do it.
  const shownSuits = suitOrder.filter((suit) => suitSlots[suit] > 0);
  const overlappedCards = shownSuits.reduce(
    (total, suit) => total + suitSlots[suit] - 1,
    0,
  );
  const rowSizes = {
    "--suit-slots": shownSuits.length,
    "--overlapped-cards": Math.max(1, overlappedCards),
  } as CSSProperties;
  return (
    <div className={`hand hand-${layout}`} style={rowSizes}>
      {shownSuits.map((suit) => (
        <div
          className="hand-suit"
          key={suit}
          style={{ "--slot-cards": suitSlots[suit] } as CSSProperties}
        >
          {ranksOf(hand[suit]).map((rank) => {
            const card = { suit, rank };
            const isPlayable = playable.some((legal) => sameCard(legal, card));
            return (
              <CardFace
                key={rank}
                card={card}
                onPlay={isPlayable ? onPlay : undefined}
              />
            );
          })}
        </div>
      ))}
    </div>
  );
}
