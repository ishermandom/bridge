// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// One hand at the table: face up as a row of cards grouped by suit, face down
// as a stack of backs, or, for a defender shown after play, as a compact hand
// diagram with one line of ranks per suit.

import {
  Card,
  Hand,
  SUITS,
  SUIT_GLYPHS,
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
}

export function HandView({
  hand,
  isFaceUp,
  playable,
  onPlay,
  layout,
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
        {SUITS.map((suit) => (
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
  return (
    <div className={`hand hand-${layout}`}>
      {SUITS.filter((suit) => hand[suit] !== 0).map((suit) => (
        <div className="hand-suit" key={suit}>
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
