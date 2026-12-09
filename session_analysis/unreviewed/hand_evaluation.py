# Copyright 2026 Ilya Sherman (ishermandom@)
# SPDX-License-Identifier: MIT
"""Sizing up a hand the way a player counts one at the table.

What an auction says about a hand is said in a player's measures — fifteen to
seventeen points, balanced, a suit good enough to overcall — so these are the
measures an inference about a hidden hand is written in. Each is the
conventional count, spelled out where players count differently.
"""

from collections.abc import Iterable, Mapping, Sequence

from session_analysis.enums import Rank, Suit
from session_analysis.models import Card, Hand

_HIGH_CARD_POINTS: Mapping[Rank, int] = {
  Rank.ACE: 4,
  Rank.KING: 3,
  Rank.QUEEN: 2,
  Rank.JACK: 1,
}

_RANKS_HIGH_TO_LOW = tuple(reversed(Rank))

# The honors a suit's quality counts, the ten among them.
_QUALITY_HONORS = frozenset(
  {Rank.ACE, Rank.KING, Rank.QUEEN, Rank.JACK, Rank.TEN}
)

# The honors the losing-trick count credits, in the order a suit must be long
# enough to hold them: an ace counts in a singleton, a king from a doubleton, a
# queen only from three cards up.
_LOSER_HONORS = (Rank.ACE, Rank.KING, Rank.QUEEN)


def ranks_in_suit(cards: Iterable[Card], suit: Suit) -> Sequence[Rank]:
  """The ranks of `suit` among `cards`, from the top down.

  For example, `(KING, TEN, FIVE)` for a hand holding ♠K105.
  """
  held = {card.rank for card in cards if card.suit is suit}
  return tuple(rank for rank in _RANKS_HIGH_TO_LOW if rank in held)


def suit_length(hand: Hand, suit: Suit) -> int:
  """How many cards of `suit` the hand holds."""
  return sum(card.suit is suit for card in hand.cards)


def high_card_points(hand: Hand) -> int:
  """Four for an ace, three for a king, two for a queen, one for a jack.

  For example, 10 for ♠AQT8 ♥J86 ♦JT2 ♣Q76.
  """
  return sum(_HIGH_CARD_POINTS.get(card.rank, 0) for card in hand.cards)


def is_balanced(hand: Hand) -> bool:
  """Whether the hand is 4-3-3-3, 4-4-3-2 or 5-3-3-2.

  That is, no void or singleton, and at most one doubleton.
  """
  shortest, next_shortest, *_ = sorted(suit_length(hand, suit) for suit in Suit)
  return shortest >= 2 and next_shortest >= 3


def total_points(hand: Hand) -> int:
  """High-card points plus a point for each card past four in any suit.

  For example, 8 for ♠J43 ♥Q7432 ♦85 ♣A52: seven high-card points and one for
  the fifth heart.
  """
  length_points = sum(max(0, suit_length(hand, suit) - 4) for suit in Suit)
  return high_card_points(hand) + length_points


def suit_quality(hand: Hand, suit: Suit) -> int:
  """The suit's length plus its honors, counting the ace down to the ten.

  For example, 8 for ♣KQJ54: five cards and three honors. A suit of 8 or more is
  the usual standard for an overcall at the two level.
  """
  ranks = ranks_in_suit(hand.cards, suit)
  return len(ranks) + sum(rank in _QUALITY_HONORS for rank in ranks)


def losers(hand: Hand) -> int:
  """The losing-trick count: the hand's likely losers, suit by suit.

  In each suit, the top three cards, or as many as there are, each count as a
  loser unless they are the ace, king or queen that the suit is long enough to
  hold up. So ♠AKxx has one loser, ♥Kxxxxx two, ♦Qx two and ♣x one: six in all
  for a hand of AKxx Kxxxxx Qx x.
  """
  total = 0
  for suit in Suit:
    ranks = ranks_in_suit(hand.cards, suit)
    counted = min(len(ranks), len(_LOSER_HONORS))
    credited = sum(honor in ranks for honor in _LOSER_HONORS[:counted])
    total += counted - credited
  return total
