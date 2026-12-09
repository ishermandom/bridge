# Copyright 2026 Ilya Sherman (ishermandom@)
# SPDX-License-Identifier: MIT
"""Opening leads as a transcript spells them: the card led, and the safe ones.

The card led is written the way the sheet writes it, so a reader sees the lead
they recorded. The leads that would have been safe are advice instead, and are
written the way a partner would give it across the table — `any spade`, `a low
heart` — so that the advice reads at a glance rather than as a list of cards to
compare against a hand.
"""

from collections.abc import Collection, Mapping, Sequence

from session_analysis import notation
from session_analysis.enums import Rank, Suit
from session_analysis.models import Card
from session_analysis.unreviewed.double_dummy_comparison import SafeLeads

# A suit's name as the advice says it, after `any` or `a low`.
_SUIT_NAMES: Mapping[Suit, str] = {
  Suit.SPADES: 'spade',
  Suit.HEARTS: 'heart',
  Suit.DIAMONDS: 'diamond',
  Suit.CLUBS: 'club',
}


def spell_card(card: Card) -> str:
  """A card as a rank, an `o` for 'of', then a suit, the ten written `T`.

  For example, `KoH` for the king of hearts and `ToS` for the ten of spades. One
  character apiece keeps every card the same length, so a ten reads at a glance
  as one rank among the rest.
  """
  return f'{card.rank.value}o{card.suit}'


def spell_safe_leads(safe_leads: SafeLeads) -> str:
  """The safe leads as a partner would say them, suit by suit, spades first.

  Each suit with a safe card in it is described by how its safe cards sit within
  what the hand held there:

  - `any spade`: every spade held was safe.
  - `a top spade`: the safe spades were the highest ones held.
  - `a low spade`: the safe spades were the lowest ones held.
  - `QoC`: one safe card in its suit is named, as `spell_card` writes it.
  - `KoD, 5oD`: safe cards that fit none of those shapes are named one by one.

  The suits' descriptions join as a list of alternatives, as in `any spade, a
  low heart or QoC`. A hand safe in every suit but one, and in that suit not at
  all, is said in one phrase rather than a list: `anything but a club`.
  """
  held = {
    suit: _ranks_in_suit(safe_leads.hand.cards, suit)
    for suit in notation.SUITS_HIGH_TO_LOW
  }
  safe = {
    suit: _ranks_in_suit(safe_leads.cards, suit)
    for suit in notation.SUITS_HIGH_TO_LOW
  }
  # Spades first, since `held` was built in that order.
  suits_held = [suit for suit, ranks in held.items() if ranks]

  wholly_safe = [suit for suit in suits_held if safe[suit] == held[suit]]
  wholly_unsafe = [suit for suit in suits_held if not safe[suit]]
  # Two safe suits at least, since with only one, `any spade` already says it.
  if (
    len(wholly_unsafe) == 1
    and len(wholly_safe) >= 2
    and len(wholly_safe) + 1 == len(suits_held)
  ):
    return f'anything but a {_SUIT_NAMES[wholly_unsafe[0]]}'

  alternatives = [
    alternative
    for suit in suits_held
    if safe[suit]
    for alternative in _spell_suit(suit, held=held[suit], safe=safe[suit])
  ]
  *rest, last = alternatives
  return f'{", ".join(rest)} or {last}' if rest else last


def _ranks_in_suit(cards: Collection[Card], suit: Suit) -> Sequence[Rank]:
  """The ranks of `suit` among `cards`, from the top down."""
  return tuple(
    rank for rank in reversed(Rank) if Card(rank=rank, suit=suit) in cards
  )


def _spell_suit(
  suit: Suit, *, held: Sequence[Rank], safe: Sequence[Rank]
) -> Sequence[str]:
  """The safe leads in one suit: one phrase, or each card where none fits.

  Both `held` and `safe` run from the top down, so the highest cards held are a
  prefix of `held` and the lowest a suffix.
  """
  name = _SUIT_NAMES[suit]
  # A lone safe card is named even where it is the only card of its suit held,
  # since `any club` would send a reader looking for clubs that are not there.
  if len(safe) == 1:
    return (spell_card(Card(rank=safe[0], suit=suit)),)
  if safe == held:
    return (f'any {name}',)
  if safe == held[: len(safe)]:
    return (f'a top {name}',)
  if safe == held[-len(safe) :]:
    return (f'a low {name}',)
  return tuple(spell_card(Card(rank=rank, suit=suit)) for rank in safe)
