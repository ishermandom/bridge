// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// One hand at the table: face up as a fan of cards sorted by suit, face down
// as a stack of backs, or, for a defender shown after play, as a compact hand
// diagram with one line of ranks per suit. Suits come in the table's order,
// trumps first.

import {
  Card,
  Hand,
  SUIT_GLYPHS,
  Suit,
  cardCount,
  rankCharacter,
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
}

export function HandView({
  hand,
  isFaceUp,
  playable,
  onPlay,
  layout,
  suitOrder,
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
            <span className={`hand-diagram-ranks suit-${suitLetter(suit)}`}>
              {hand[suit] === 0
                ? "—"
                : ranksOf(hand[suit]).map(rankCharacter).join(" ")}
            </span>
          </div>
        ))}
      </div>
    );
  }
  // One fan, suit after suit: each card's corner names its suit, so the suits
  // need no gap between them.
  const cards: Card[] = suitOrder.flatMap((suit) =>
    ranksOf(hand[suit]).map((rank) => ({ suit, rank })),
  );
  return (
    <div className={`hand hand-${layout}`}>
      {cards.map((card) => {
        const isPlayable = playable.some((legal) => sameCard(legal, card));
        return (
          <CardFace
            key={`${card.suit}-${card.rank}`}
            card={card}
            onPlay={isPlayable ? onPlay : undefined}
          />
        );
      })}
    </div>
  );
}
