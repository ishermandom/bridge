# Copyright 2026 Ilya Sherman (ishermandom@)
# SPDX-License-Identifier: MIT
"""Tests for solving a deal, whole and after one opening lead.

What these tests are really checking is the adaptation onto the solver: a seat,
a strain, a rank or a leader wired up wrongly moves their answers a long way,
because the deals are built so that everything turns on who holds what.

The deals themselves, and the reasoning their answers rest on, are in
`testing.deals` — which is also where the case for reasoning an answer out
rather than restating the search is made.
"""

import subprocess
import sys
import textwrap
from dataclasses import dataclass
from pathlib import Path

import pytest

from session_analysis.enums import Direction, Rank, Strain, Suit
from session_analysis.models import Card
from session_analysis.testing.deals import (
  a_deal_the_lead_decides,
  a_suit_to_each_seat,
)
from session_analysis.unreviewed.double_dummy_solving import (
  solve_table,
  tricks_after_each_lead,
  tricks_after_each_lead_in_deals,
  tricks_after_lead,
)

# --- after one opening lead ---


def test_the_hand_holding_every_trump_takes_every_trick() -> None:
  tricks = tricks_after_lead(
    a_suit_to_each_seat(),
    declarer=Direction.NORTH,
    strain=Strain.SPADES,
    opening_lead=Card(rank=Rank.TWO, suit=Suit.HEARTS),
  )

  # North declares in spades holding all thirteen of them. East, on lead, has
  # only hearts; North alone can ruff, wins the trick, and then runs the trumps
  # nobody else holds a card of.
  assert tricks == 13


def test_a_declarer_whose_side_holds_no_trump_takes_none() -> None:
  tricks = tricks_after_lead(
    a_suit_to_each_seat(),
    declarer=Direction.EAST,
    strain=Strain.SPADES,
    opening_lead=Card(rank=Rank.TWO, suit=Suit.DIAMONDS),
  )

  # The same deal played from the other side: East declares in spades while
  # North holds every one. South leads a diamond, North ruffs it away, and the
  # trumps run for the defenders instead.
  assert tricks == 0


def test_the_strain_changes_what_the_same_deal_yields() -> None:
  tricks = tricks_after_lead(
    a_suit_to_each_seat(),
    declarer=Direction.NORTH,
    strain=Strain.NOTRUMP,
    opening_lead=Card(rank=Rank.TWO, suit=Suit.HEARTS),
  )

  # North declaring the deal above took all thirteen with spades as trumps. In
  # notrump nothing ruffs, so East simply cashes the hearts nobody can beat.
  assert tricks == 0


def test_a_ten_is_led_by_the_letter_the_solver_reads() -> None:
  tricks = tricks_after_lead(
    a_suit_to_each_seat(),
    declarer=Direction.NORTH,
    strain=Strain.NOTRUMP,
    opening_lead=Card(rank=Rank.TEN, suit=Suit.HEARTS),
  )

  # The canonical ten is `T` on both sides of the adaptation; the sheet is what
  # writes it as two characters. A ten spelled `10` would leave the solver
  # reading a hand of twelve cards and a stray one, so the call would raise
  # rather than answer.
  assert tricks == 0


def test_the_card_led_changes_what_remains_of_the_deal() -> None:
  held = tricks_after_lead(
    a_deal_the_lead_decides(),
    declarer=Direction.SOUTH,
    strain=Strain.NOTRUMP,
    opening_lead=Card(rank=Rank.ACE, suit=Suit.HEARTS),
  )
  given = tricks_after_lead(
    a_deal_the_lead_decides(),
    declarer=Direction.SOUTH,
    strain=Strain.NOTRUMP,
    opening_lead=Card(rank=Rank.TWO, suit=Suit.SPADES),
  )

  # West's four hearts are the defense's only winners anywhere, and only a heart
  # lead cashes them, North being void and discarding. Any other lead puts North
  # in to run thirteen winners the defense never interrupts. Nothing about the
  # deal changes between the two calls but the card led.
  assert held == 9
  assert given == 13


def test_a_lead_the_leading_hand_does_not_hold_is_refused() -> None:
  # West holds the clubs, and it is East on lead against North.
  # `tricks_after_lead` states that as a precondition rather than checking it,
  # so an impossible position comes back as an error rather than as a number
  # that means nothing. `DDSError` is a `RuntimeError`, and naming the base
  # keeps the library's private module out of this test.
  with pytest.raises(RuntimeError):
    tricks_after_lead(
      a_suit_to_each_seat(),
      declarer=Direction.NORTH,
      strain=Strain.NOTRUMP,
      opening_lead=Card(rank=Rank.TWO, suit=Suit.CLUBS),
    )


# --- after every opening lead ---


def test_every_card_in_the_leading_hand_is_answered() -> None:
  tricks = tricks_after_each_lead(
    a_suit_to_each_seat(),
    declarer=Direction.NORTH,
    strain=Strain.NOTRUMP,
  )

  # East is on lead against North and holds every heart, the ten among them,
  # which the solver names by the same `T` this project's ranks use.
  assert set(tricks) == {Card(rank=rank, suit=Suit.HEARTS) for rank in Rank}


def test_each_lead_is_answered_with_what_it_leaves_declarer() -> None:
  tricks = tricks_after_each_lead(
    a_deal_the_lead_decides(),
    declarer=Direction.SOUTH,
    strain=Strain.NOTRUMP,
  )

  # West's four hearts each cash the defense's four tricks and hold South to
  # nine; any other card lets North run thirteen winners.
  hearts = {count for card, count in tricks.items() if card.suit is Suit.HEARTS}
  others = {
    count for card, count in tricks.items() if card.suit is not Suit.HEARTS
  }
  assert hearts == {9}
  assert others == {13}


def test_many_deals_at_once_answer_as_each_would_alone() -> None:
  deals = [a_deal_the_lead_decides(), a_suit_to_each_seat()]

  together = tricks_after_each_lead_in_deals(
    deals, declarer=Direction.SOUTH, strain=Strain.NOTRUMP
  )

  assert list(together) == [
    tricks_after_each_lead(
      deal, declarer=Direction.SOUTH, strain=Strain.NOTRUMP
    )
    for deal in deals
  ]


# --- the whole deal's table ---


def test_a_table_answers_for_every_declarer_in_every_strain() -> None:
  table = solve_table(a_suit_to_each_seat())

  assert {seat: set(row) for seat, row in table.items()} == {
    seat: set(Strain) for seat in Direction
  }


def test_a_table_answers_for_both_sides_of_one_deal() -> None:
  table = solve_table(a_suit_to_each_seat())

  # North holds every spade and East none, so with spades as trumps North takes
  # all thirteen and East, declaring the same strain, takes nothing.
  assert table[Direction.NORTH][Strain.SPADES] == 13
  assert table[Direction.EAST][Strain.SPADES] == 0


def test_a_table_cell_assumes_the_defenses_best_lead() -> None:
  table = solve_table(a_deal_the_lead_decides())

  # A heart lead holds South to nine in notrump, where any other lets South take
  # all thirteen; the table states the count the best lead holds declarer to.
  assert table[Direction.SOUTH][Strain.NOTRUMP] == 9


# --- importing the solver ---


@dataclass(frozen=True)
class FreshImport:
  """What a fresh interpreter holds after importing the solver module."""

  lazy_import_mode: str
  has_lazy_import_filter: bool
  loaded_modules: frozenset[str]


@pytest.fixture(scope='module')
def fresh_import() -> FreshImport:
  """The solver module imported once, in a fresh interpreter.

  The test process can't show what one import loads, since every test module's
  imports land in that same process.
  """
  script = textwrap.dedent("""
    import sys
    import session_analysis.unreviewed.double_dummy_solving
    print(sys.get_lazy_imports())
    print(sys.get_lazy_imports_filter() is not None)
    print(*sorted(sys.modules), sep='\\n')
  """)
  # The repo root, from which `session_analysis` is importable.
  repo_root = Path(__file__).parents[2]
  completed = subprocess.run(
    [sys.executable, '-c', script],
    cwd=repo_root,
    capture_output=True,
    text=True,
    check=True,
  )
  mode, has_filter, *modules = completed.stdout.splitlines()
  return FreshImport(
    lazy_import_mode=mode,
    has_lazy_import_filter=has_filter == 'True',
    loaded_modules=frozenset(modules),
  )


@pytest.mark.slow
def test_importing_the_solver_loads_no_plotting_library(
  fresh_import: FreshImport,
) -> None:
  # The plotting stack endplay's deal generator imports; the solver never uses
  # it.
  plotting = {'matplotlib', 'numpy', 'pyparsing', 'tqdm'}

  assert not plotting & fresh_import.loaded_modules


@pytest.mark.slow
def test_importing_the_solver_leaves_later_imports_eager(
  fresh_import: FreshImport,
) -> None:
  assert fresh_import.lazy_import_mode == 'normal'
  assert not fresh_import.has_lazy_import_filter
