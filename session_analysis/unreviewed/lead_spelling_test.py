# Copyright 2026 Ilya Sherman (ishermandom@)
# SPDX-License-Identifier: MIT
"""Tests for spelling the card led and the leads that would have been safe."""

from collections.abc import Sequence

from session_analysis.enums import Rank, Suit
from session_analysis.models import Card
from session_analysis.notation import hand_from_holdings
from session_analysis.unreviewed.double_dummy_comparison import SafeLeads
from session_analysis.unreviewed.lead_spelling import (
  spell_card,
  spell_safe_leads,
)


def _spell(*, hand: Sequence[str], safe: Sequence[str]) -> str:
  """Spell the safe leads from `hand`.

  Both are written as four holdings, spades first, the way a hand diagram reads:
  `['KQ72', 'AJ5', 'T986', 'Q4']`.
  """
  return spell_safe_leads(
    SafeLeads(
      cards=frozenset(hand_from_holdings(safe).cards),
      hand=hand_from_holdings(hand),
    )
  )


# --- the card led ---


def test_a_card_is_its_rank_an_o_and_its_suit() -> None:
  assert spell_card(Card(rank=Rank.KING, suit=Suit.HEARTS)) == 'KoH'


def test_a_ten_is_written_as_one_character() -> None:
  assert spell_card(Card(rank=Rank.TEN, suit=Suit.SPADES)) == 'ToS'


# --- one suit's safe leads ---


def test_every_card_of_a_suit_safe_is_any_of_that_suit() -> None:
  spelled = _spell(
    hand=['KQ72', 'AJ5', 'T986', 'Q4'], safe=['KQ72', '', '', '']
  )

  assert spelled == 'any spade'


def test_the_highest_cards_of_a_suit_safe_are_a_top_one() -> None:
  spelled = _spell(hand=['KQ72', 'AJ5', 'T986', 'Q4'], safe=['KQ', '', '', ''])

  assert spelled == 'a top spade'


def test_the_lowest_cards_of_a_suit_safe_are_a_low_one() -> None:
  spelled = _spell(hand=['KQ72', 'AJ5', 'T986', 'Q4'], safe=['72', '', '', ''])

  assert spelled == 'a low spade'


def test_a_lone_safe_card_in_a_longer_suit_is_named() -> None:
  spelled = _spell(hand=['KQ72', 'AJ5', 'T986', 'Q4'], safe=['', '', '', 'Q'])

  assert spelled == 'QoC'


def test_a_safe_singleton_is_named_rather_than_called_any() -> None:
  spelled = _spell(hand=['KQ72', 'AJ52', 'T986', 'Q'], safe=['', '', '', 'Q'])

  # Every club held was safe, but `any club` would suggest more than one.
  assert spelled == 'QoC'


def test_safe_cards_fitting_no_phrase_are_named_one_by_one() -> None:
  spelled = _spell(hand=['KQ72', 'AJ5', 'KT54', 'Q4'], safe=['', '', 'K54', ''])

  # Neither the highest diamonds held nor the lowest: the ten between them cost.
  assert spelled == 'KoD, 5oD or 4oD'


# --- several suits ---


def test_two_suits_are_joined_as_alternatives() -> None:
  spelled = _spell(
    hand=['KQ72', 'AJ5', 'T986', 'Q4'], safe=['KQ72', 'J5', '', '']
  )

  assert spelled == 'any spade or a low heart'


def test_more_than_two_alternatives_are_listed_with_commas() -> None:
  spelled = _spell(
    hand=['KQ72', 'AJ5', 'T986', 'Q4'], safe=['KQ72', 'J5', '', 'Q']
  )

  assert spelled == 'any spade, a low heart or QoC'


def test_a_hand_safe_in_all_but_one_suit_is_anything_but_that_suit() -> None:
  spelled = _spell(
    hand=['AQT8', 'J86', 'JT2', 'Q76'], safe=['AQT8', 'J86', 'JT2', '']
  )

  assert spelled == 'anything but a club'


def test_anything_but_needs_the_remaining_suit_wholly_unsafe() -> None:
  spelled = _spell(
    hand=['AQT8', 'J86', 'JT2', 'Q76'], safe=['AQT8', 'J86', 'JT2', 'Q']
  )

  # The queen of clubs was safe too, so `anything but a club` would be wrong.
  assert spelled == 'any spade, any heart, any diamond or QoC'


def test_one_safe_suit_beside_one_unsafe_is_any_of_the_safe_one() -> None:
  spelled = _spell(
    hand=['AQT8765', '', '', 'Q76432'], safe=['AQT8765', '', '', '']
  )

  # The hand holds only two suits, so `any spade` says the same as
  # `anything but a club` and more directly.
  assert spelled == 'any spade'
