# Copyright 2026 Ilya Sherman (ishermandom@)
# SPDX-License-Identifier: MIT
"""Tests for sizing up a hand: points, shape, suit quality and losers."""

import pytest

from session_analysis.enums import Rank, Suit
from session_analysis.notation import hand_from_holdings
from session_analysis.unreviewed.hand_evaluation import (
  high_card_points,
  is_balanced,
  losers,
  ranks_in_suit,
  suit_length,
  suit_quality,
  total_points,
)

# --- the cards of a suit ---


def test_a_suit_s_ranks_run_from_the_top_down() -> None:
  hand = hand_from_holdings(['5TK', 'A', '', ''])

  assert ranks_in_suit(hand.cards, Suit.SPADES) == (
    Rank.KING,
    Rank.TEN,
    Rank.FIVE,
  )


def test_a_suit_s_length_counts_its_cards() -> None:
  hand = hand_from_holdings(['AQT8', 'J86', 'JT2', 'Q76'])

  assert suit_length(hand, Suit.HEARTS) == 3


# --- points ---


def test_high_card_points_count_four_three_two_one() -> None:
  hand = hand_from_holdings(['AQT8', 'J86', 'JT2', 'Q76'])

  # The ace and queen of spades make six, the two jacks two, the ♣Q two more.
  assert high_card_points(hand) == 10


def test_total_points_add_one_for_each_card_past_four() -> None:
  # Seven high-card points, and a fifth heart.
  hand = hand_from_holdings(['J43', 'Q7432', '85', 'A52'])

  assert total_points(hand) == 8


# --- shape ---


@pytest.mark.parametrize(
  'holdings',
  [
    ['AQT8', 'J86', 'JT2', 'Q76'],
    ['AQT8', 'J862', 'JT2', 'Q7'],
    ['AQT87', 'J86', 'JT2', 'Q7'],
  ],
)
def test_four_three_three_three_and_its_kin_are_balanced(
  holdings: list[str],
) -> None:
  assert is_balanced(hand_from_holdings(holdings))


@pytest.mark.parametrize(
  'holdings',
  [
    ['AQT87', 'J862', 'JT', 'Q7'],
    ['AQT8', 'J862', 'JT92', 'Q'],
  ],
)
def test_two_doubletons_or_a_singleton_are_unbalanced(
  holdings: list[str],
) -> None:
  assert not is_balanced(hand_from_holdings(holdings))


# --- suit quality ---


def test_suit_quality_is_length_plus_honors() -> None:
  hand = hand_from_holdings(['A2', '432', '432', 'KQJ54'])

  assert suit_quality(hand, Suit.CLUBS) == 8


def test_the_ten_counts_as_an_honor_for_suit_quality() -> None:
  hand = hand_from_holdings(['A2', '432', '432', 'T9876'])

  assert suit_quality(hand, Suit.CLUBS) == 6


# --- losers ---


def test_losers_count_the_top_three_cards_of_each_suit() -> None:
  # One loser in spades, two in hearts, two in diamonds, one in clubs.
  hand = hand_from_holdings(['AK32', 'K65432', 'Q2', '2'])

  assert losers(hand) == 6


def test_a_queen_in_a_doubleton_saves_no_loser() -> None:
  # The other three suits are solid, so every loser is in spades: the queen
  # falls under the ace and king, and Qx loses two tricks, as xx would.
  hand = hand_from_holdings(['Q2', 'AKQ', 'AKQ2', 'AKQ2'])

  assert losers(hand) == 2


def test_a_singleton_ace_is_no_loser() -> None:
  hand = hand_from_holdings(['A', 'AKQ2', 'AKQ2', 'AKQ2'])

  assert losers(hand) == 0
