// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// One card drawn as a small face, with a four-color deck so suits are easy to
// tell apart at a glance; and the inline form of a card, for prose and tables.

import {
  Card,
  SUIT_GLYPHS,
  rankCharacter,
  spokenRank,
  suitLetter,
} from "../model/cards";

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
      aria-label={`${spokenRank(card.rank)} of ${SUIT_GLYPHS[card.suit]}`}
    >
      {/* The corner index, as on a real card: the part of each card that shows
          in a fanned hand. */}
      <span className="card-index">
        <span className="card-rank">{rankCharacter(card.rank)}</span>
        <span className="card-pip">{SUIT_GLYPHS[card.suit]}</span>
      </span>
    </button>
  );
}

export function CardBack() {
  return <div className="card card-back" aria-hidden="true" />;
}

/**
 * A card as colored inline text, such as ♠T. Its suit symbol and rank each
 * get a span, so a table can give them fixed widths and line its cards up.
 */
export function CardText({ card }: { readonly card: Card }) {
  return (
    <span className={`card-text suit-${suitLetter(card.suit)}`}>
      <span className="card-text-suit">{SUIT_GLYPHS[card.suit]}</span>
      <span className="card-text-rank">{rankCharacter(card.rank)}</span>
    </span>
  );
}
