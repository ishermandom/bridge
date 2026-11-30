// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// One hand at the table: face up as a row of cards grouped by suit, or face
// down as a stack of backs.

import {
  Card,
  Hand,
  SUITS,
  cardCount,
  ranksOf,
  sameCard,
} from "../model/cards";
import { CardBack, CardFace } from "./CardFace";

interface HandViewProps {
  readonly hand: Hand;
  readonly isFaceUp: boolean;
  /** The cards that may be played now; empty when it isn't this hand's turn. */
  readonly playable: readonly Card[];
  readonly onPlay: (card: Card) => void;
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
