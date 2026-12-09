// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// One card drawn as a small face, with a four-color deck so suits are easy to
// tell apart at a glance; and the inline form of a card for prose.

import { Card, SUIT_GLYPHS, rankLabel, suitLetter } from "../model/cards";

interface CardFaceProps {
  readonly card: Card;
  /** Present only when the card may be played now. */
  readonly onPlay?: (card: Card) => void;
  readonly highlight?: "winner" | "costly";
}

export function CardFace({ card, onPlay, highlight }: CardFaceProps) {
  const classes = [
    "card",
    `suit-${suitLetter(card.suit)}`,
    onPlay ? "playable" : "",
    highlight ? `card-${highlight}` : "",
  ].join(" ");
  return (
    <button
      className={classes}
      disabled={!onPlay}
      onClick={() => onPlay?.(card)}
      aria-label={`${rankLabel(card.rank)} of ${SUIT_GLYPHS[card.suit]}`}
    >
      {/* The corner index, as on a real card: the part of each card that shows
          in a fanned hand. */}
      <span className="card-index">
        <span className="card-rank">{rankLabel(card.rank)}</span>
        <span className="card-pip">{SUIT_GLYPHS[card.suit]}</span>
      </span>
    </button>
  );
}

export function CardBack() {
  return <div className="card card-back" aria-hidden="true" />;
}

/** A card as colored inline text, such as ♠10. */
export function CardText({ card }: { readonly card: Card }) {
  return (
    <span className={`suit-${suitLetter(card.suit)}`}>
      {SUIT_GLYPHS[card.suit]}
      {rankLabel(card.rank)}
    </span>
  );
}
