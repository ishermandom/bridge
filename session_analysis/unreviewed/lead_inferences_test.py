# Copyright 2026 Ilya Sherman (ishermandom@)
# SPDX-License-Identifier: MIT
"""Tests for the inferences kept per board, against the deals they describe.

Each kept board's rules were written to describe what its auction said, so the
deal as it lay should fit them, hand by hand, except where the player found a
hand at the table out of keeping with its own bidding. Checking that catches a
rule miswritten in the transcription from conversation to code.
"""

import datetime

from session_analysis.enums import Direction
from session_analysis.models import Hand
from session_analysis.notation import hand_from_holdings
from session_analysis.unreviewed.lead_inferences import (
  SETTLED,
  BoardInferences,
  find_inferences,
)

_DECEMBER_7 = datetime.date(2026, 12, 7)


def _settled_board(board: int) -> BoardInferences:
  """The kept entry for a board of the 2026-12-07 session."""
  entry = find_inferences(SETTLED, _DECEMBER_7, board)
  assert entry
  return entry


def _hand(holdings: str) -> Hand:
  """A hand written as a deal writes one, suits split by dots: `AK.Q..T98`."""
  return hand_from_holdings(holdings.split('.'))


# --- finding an entry ---


def test_an_entry_is_found_by_its_session_s_date_and_its_board() -> None:
  entry = find_inferences(SETTLED, _DECEMBER_7, 16)

  assert entry
  assert entry.leader_hand == '98763.AJ964.Q8.Q'


def test_a_board_no_entry_is_kept_for_finds_none() -> None:
  assert find_inferences(SETTLED, _DECEMBER_7, 1) is None


# --- the deals as they lay ---


def test_board_7_s_actual_hands_fit_its_rules() -> None:
  rules = _settled_board(7).rules
  hands = {
    Direction.NORTH: _hand('J43.Q7432.85.A52'),
    Direction.EAST: _hand('K962.9.K9763.J84'),
    Direction.SOUTH: _hand('75.AKT5.AQ4.KT93'),
  }

  assert {seat: rules[seat](hand) for seat, hand in hands.items()} == {
    Direction.NORTH: True,
    Direction.EAST: True,
    Direction.SOUTH: True,
  }


def test_board_16_s_actual_hands_fit_its_rules() -> None:
  rules = _settled_board(16).rules
  hands = {
    Direction.NORTH: _hand('K5.Q32.A6.A87642'),
    Direction.SOUTH: _hand('A42.85.T5432.T53'),
    Direction.WEST: _hand('QJT.KT7.KJ97.KJ9'),
  }

  assert {seat: rules[seat](hand) for seat, hand in hands.items()} == {
    Direction.NORTH: True,
    Direction.SOUTH: True,
    Direction.WEST: True,
  }


def test_board_18_s_actual_hands_fit_all_but_the_unexpected_raise() -> None:
  rules = _settled_board(18).rules
  hands = {
    Direction.NORTH: _hand('T.A5.AJ98642.T98'),
    Direction.SOUTH: _hand('QJ76.J.K73.AKJ73'),
    Direction.WEST: _hand('AK543.8643.5.654'),
  }

  # West raised to 3♥ with four hearts, where the player expected a jump to 4♥.
  assert {seat: rules[seat](hand) for seat, hand in hands.items()} == {
    Direction.NORTH: True,
    Direction.SOUTH: True,
    Direction.WEST: False,
  }


# --- the lead-directing double not made ---


def test_a_pass_of_the_transfer_denies_touching_diamond_honors() -> None:
  east = _settled_board(7).rules[Direction.EAST]

  # KQ at the head of five diamonds would have doubled 2♦ for the lead.
  assert not east(_hand('K962.9.KQ954.J84'))


def test_a_pass_of_the_transfer_allows_a_diamond_tenace() -> None:
  east = _settled_board(7).rules[Direction.EAST]

  # AQ is a tenace, which a lead through the declarer's side would not help.
  assert east(_hand('K962.9.AQ954.J84'))
