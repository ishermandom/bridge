# Copyright 2026 Ilya Sherman (ishermandom@)
# SPDX-License-Identifier: MIT
"""Solving a deal double-dummy: whole, and from one particular opening lead.

A double-dummy table states what best play by both sides yields, and best play
by the defense includes its choice of lead — so a table answers what the *best*
lead holds declarer to and nothing about any other. A source may publish that
table, but not always in full, so `solve_table` solves all twenty cells from the
deal. The lead actually made leaves a different position, and finding what that
position yields is a search no table can stand in for. `tricks_after_lead` runs
that search, and `tricks_after_each_lead` runs it for every card the leader
could have chosen, which says which leads would have done as well as the best.

It is the project's only seam onto a double-dummy solver. Everything else states
the question in this project's own terms — a `Deal`, a `Direction`, a `Strain`,
a `Card` — and this module alone knows how the solver spells them. Keeping the
adaptation in one place is what makes the solver replaceable: `endplay` bundles
Bo Haglund's double-dummy solver and is the only Python package that ships it in
a usable form today, but it is a thin wrapper around a copy of that solver
frozen at an old release, so the day may come to swap the package out.

The count that comes back is declarer's, as a published table's cells are, so
the two compare directly and their difference is what the opening lead cost.
"""

import functools
import sys
from collections.abc import Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager

from session_analysis import notation
from session_analysis.enums import Direction, Rank, Strain, Suit
from session_analysis.models import (
  Card,
  Deal,
  SolvedDoubleDummyTricks,
)


@contextmanager
def _imports_deferred_within(package: str) -> Iterator[None]:
  """Defers each import that `package`'s own modules make while the block runs.

  A deferred import binds its name to a placeholder, and the module loads only
  if code later uses that name. Imports made by any other module load at once,
  as usual.

  The deferral works through Python's lazy-import mode and filter, which apply
  to the whole process, so the block restores both when it exits. Left on, they
  would slow every later import, and the slowdowns would add up to more than the
  deferral saves.
  """

  def is_within_package(
    importer: str | None, imported: str, fromlist: tuple[str, ...] | None
  ) -> bool:
    # An import made by code run through `exec` names no importing module, and
    # stays eager.
    if importer is None:
      return False
    return importer == package or importer.startswith(f'{package}.')

  previous_mode = sys.get_lazy_imports()
  previous_filter = sys.get_lazy_imports_filter()
  # "all" lets any import be deferred, and the filter narrows that to the
  # imports made from within the package.
  sys.set_lazy_imports_filter(is_within_package)
  sys.set_lazy_imports('all')
  try:
    yield
  finally:
    sys.set_lazy_imports(previous_mode)
    sys.set_lazy_imports_filter(previous_filter)


# endplay's `__init__` star-imports its deal generator, and the deal generator
# imports matplotlib, numpy, pyparsing and tqdm, a plotting stack that takes
# about 0.16s to load. This module never deals or plots, so endplay's own
# imports are deferred, and the plotting stack never loads.
with _imports_deferred_within('endplay'):
  import endplay.dds
  import endplay.types

_SOLVER_SEATS: Mapping[Direction, endplay.types.Player] = {
  Direction.NORTH: endplay.types.Player.north,
  Direction.EAST: endplay.types.Player.east,
  Direction.SOUTH: endplay.types.Player.south,
  Direction.WEST: endplay.types.Player.west,
}

_SOLVER_STRAINS: Mapping[Strain, endplay.types.Denom] = {
  Strain.CLUBS: endplay.types.Denom.clubs,
  Strain.DIAMONDS: endplay.types.Denom.diamonds,
  Strain.HEARTS: endplay.types.Denom.hearts,
  Strain.SPADES: endplay.types.Denom.spades,
  Strain.NOTRUMP: endplay.types.Denom.nt,
}

# The most deals the solver accepts in one search of many.
_DEALS_PER_SEARCH = 200

_SUITS_FROM_SOLVER: Mapping[endplay.types.Denom, Suit] = {
  endplay.types.Denom.clubs: Suit.CLUBS,
  endplay.types.Denom.diamonds: Suit.DIAMONDS,
  endplay.types.Denom.hearts: Suit.HEARTS,
  endplay.types.Denom.spades: Suit.SPADES,
}

# The seats a written deal names in turn. The order is the notation's rather
# than ours, so it is spelled out here instead of taken from the enum's own
# declaration order.
_WRITTEN_SEATS = (
  Direction.NORTH,
  Direction.EAST,
  Direction.SOUTH,
  Direction.WEST,
)


def solve_table(deal: Deal) -> SolvedDoubleDummyTricks:
  """Every declarer's tricks in every strain, with best play by both sides.

  Args:
    deal: the four hands, which must be well formed — four seats, thirteen
      cards each, no card twice.

  Returns:
    All twenty cells, keyed by declarer and then by strain. Each assumes the
    defense's best opening lead, as a published table's cells do, so the two
    compare cell for cell.

  Raises:
    KeyError: if the deal states no hand for some seat.
    endplay._dds.DDSError: if the deal is malformed.

  `deal_checks.find_deal_issues` establishes the precondition and reports why it
  fails, which is why this raises rather than repeating the check.
  """
  return _solved_table(_written_deal(deal))


@functools.cache
def _solved_table(written_deal: str) -> SolvedDoubleDummyTricks:
  """The table `solve_table` returns, solved once per written deal.

  The same deal can reach the solver many times in one process — a session
  captured in two formats, or the tests parsing their few sample captures over
  and over — and each solve takes tens of milliseconds to give the same answer.

  Every caller shares the one table, read-only so that no caller can change what
  the others see. The return type, `SolvedDoubleDummyTricks`, is a nested
  read-only `Mapping`, so the type checker rejects any write to the table.
  """
  table = endplay.dds.calc_dd_table(endplay.types.Deal(written_deal))

  # The solver's table, like its play analysis, comes back untyped, so each
  # count is converted at this boundary rather than travelling on unchecked.
  return {
    seat: {
      strain: int(table[solver_strain, solver_seat])
      for strain, solver_strain in _SOLVER_STRAINS.items()
    }
    for seat, solver_seat in _SOLVER_SEATS.items()
  }


def tricks_after_lead(
  deal: Deal,
  *,
  declarer: Direction,
  strain: Strain,
  opening_lead: Card,
) -> int:
  """Declarer's tricks with best play by both sides after that opening lead.

  Args:
    deal: the four hands, which must be well formed — four seats, thirteen
      cards each, no card twice.
    declarer: the seat that played the contract. Who leads follows from it,
      being the seat to its left.
    strain: what the contract was played in.
    opening_lead: the card actually led, which must be in the leading hand.

  Returns:
    How many of the thirteen tricks declarer takes, counting from the position
    the lead leaves rather than from the start of the deal.

  Raises:
    KeyError: if the deal states no hand for some seat.
    endplay._dds.DDSError: if the deal is malformed or the lead is not in the
      leading hand.

  Both preconditions are established, and reported as issues, by
  `deal_checks.find_deal_issues` and `deal_checks.find_lead_issues`.
  `tricks_after_lead` raises rather than repeating those checks, so that a
  caller which skipped them hears about it instead of receiving a number that
  means nothing.
  """
  position = _position_on_lead(deal, declarer=declarer, strain=strain)

  # The solver reports the position before the first card and after each one, so
  # a single lead comes back as two counts and the second is the one wanted.
  # Unpacking rather than indexing is what holds it to two: any other number of
  # counts would mean this adaptation has misread the solver's contract, and the
  # unpacking then fails loudly instead of quietly taking the wrong one.
  _, after_lead = endplay.dds.analyse_play(
    position, [_written_card(opening_lead)]
  )
  # The solver's result type carries no element annotation, so the count arrives
  # untyped. Converting narrows it here, at the one boundary this project has
  # onto the library, rather than letting an unchecked value travel on as though
  # it had been verified.
  return int(after_lead)


def tricks_after_each_lead(
  deal: Deal, *, declarer: Direction, strain: Strain
) -> Mapping[Card, int]:
  """Declarer's tricks after each opening lead the leading hand could make.

  For example, where West could hold South to nine tricks in notrump by leading
  a heart and gives South all thirteen with anything else, each of West's hearts
  maps to 9 and each of West's other cards to 13.

  Args:
    deal: the four hands, which must be well formed — four seats, thirteen
      cards each, no card twice.
    declarer: the seat that played the contract. Who leads follows from it,
      being the seat to its left.
    strain: what the contract was played in.

  Returns:
    Every card in the leading hand, each mapped to the count
    `tricks_after_lead` gives for that card. The least of the counts is the
    deal's own double-dummy count, the one `solve_table` states.

  Raises:
    KeyError: if the deal states no hand for some seat.
    endplay._dds.DDSError: if the deal is malformed.

  `deal_checks.find_deal_issues` establishes the precondition, which is why this
  raises rather than repeating the check.
  """
  position = _position_on_lead(deal, declarer=declarer, strain=strain)
  return _declarer_tricks(endplay.dds.solve_board(position))


def tricks_after_each_lead_in_deals(
  deals: Sequence[Deal], *, declarer: Direction, strain: Strain
) -> Sequence[Mapping[Card, int]]:
  """`tricks_after_each_lead` for each of many deals, in the order given.

  For example, a thousand deals sharing a leader's hand, as a lead simulation
  deals them, come back as a thousand mappings from that hand's cards to
  declarer's tricks. The solver searches many deals at once, on several threads,
  about three times as fast as one deal at a time.

  Raises:
    KeyError: if some deal states no hand for some seat.
    endplay._dds.DDSError: if some deal is malformed.
  """
  tricks: list[Mapping[Card, int]] = []
  for start in range(0, len(deals), _DEALS_PER_SEARCH):
    positions = [
      _position_on_lead(deal, declarer=declarer, strain=strain)
      for deal in deals[start : start + _DEALS_PER_SEARCH]
    ]
    tricks.extend(
      _declarer_tricks(solved)
      for solved in endplay.dds.solve_all_boards(positions)
    )
  return tricks


def _declarer_tricks(
  solved: Iterable[tuple[endplay.types.Card, int]],
) -> Mapping[Card, int]:
  """Declarer's tricks after each card the solver scored for the leader."""
  return {
    # The solver counts the tricks of the side to play, which on the opening
    # lead is the defense, so declarer's share is what remains of the thirteen.
    _card_from_solver(card): 13 - defenders_tricks
    for card, defenders_tricks in solved
  }


def _position_on_lead(
  deal: Deal, *, declarer: Direction, strain: Strain
) -> endplay.types.Deal:
  """The deal as the solver holds it, with the opening lead still to come."""
  position = endplay.types.Deal(
    _written_deal(deal), first=_SOLVER_SEATS[declarer.left_hand_opponent]
  )
  position.trump = _SOLVER_STRAINS[strain]
  return position


def _card_from_solver(card: endplay.types.Card) -> Card:
  """A card the solver names, as this project's own `Card`."""
  # The solver's rank abbreviations are the letters this project's ranks use, a
  # ten `T` on both sides, so a rank needs no table. Its suits have no letter of
  # their own to read back, so a suit does.
  return Card(rank=Rank(card.rank.abbr), suit=_SUITS_FROM_SOLVER[card.suit])


def _written_deal(deal: Deal) -> str:
  """The deal as the solver spells one: four hands, from North clockwise.

  Each hand is spelled the way a PBN deal writes one, which the solver reads.
  """
  hands = ' '.join(
    notation.written_hand(deal.hands[seat]) for seat in _WRITTEN_SEATS
  )
  return f'N:{hands}'


def _written_card(card: Card) -> str:
  """A card as the solver spells one: its suit, then its rank."""
  # Both halves are already the letters the solver reads — a ten is `T` on both
  # sides — so the spelling is a concatenation rather than a translation.
  return f'{card.suit.value}{card.rank.value}'
