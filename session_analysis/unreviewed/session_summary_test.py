# Copyright 2026 Ilya Sherman (ishermandom@)
# SPDX-License-Identifier: MIT
"""Tests for totalling a session by role, by seat, and as a whole.

Summarizing is pure, so every test builds its boards in memory. Each board
carries its top as reconciliation stores it, and the double-dummy counts are
handed in already made, as the transcript hands them. Working out the tops is
`reconciliation`'s to test and making the counts `double_dummy_comparison`'s;
what is tested here is how they are added up.
"""

from collections.abc import Mapping
from decimal import Decimal

from session_analysis.enums import (
  Direction,
  Penalty,
  SeatingSource,
  Side,
  Strain,
  Vulnerability,
)
from session_analysis.models import (
  Board,
  BoardNumber,
  Contract,
  Outcome,
  PairIdentity,
  Passout,
  PlayedContract,
  PlayerSeat,
  Result,
  Schedule,
  Seating,
)
from session_analysis.unreviewed.double_dummy_comparison import (
  BoardComparison,
)
from session_analysis.unreviewed.session_summary import (
  SessionSummary,
  Totals,
  summarize,
)


def _make_board(
  number: int,
  *,
  declarer: Direction,
  matchpoints: float | None = None,
  top: float | None = None,
  our_side: Side = Side.EAST_WEST,
) -> Board:
  """A board we sat `our_side` on, played in a contract by `declarer`.

  The contract and result are fixed, at values nothing here asserts on: which
  side declared is all the grouping reads from them.
  """
  return Board(
    number=BoardNumber(
      raw=str(number),
      schedule=Schedule(
        number=number,
        dealer=Direction.NORTH,
        vulnerability=Vulnerability.NONE,
      ),
    ),
    outcome=Outcome(
      raw=f'4S{declarer}',
      resolution=PlayedContract(
        contract=Contract(
          level=4, strain=Strain.SPADES, declarer=declarer, penalty=Penalty.NONE
        ),
        result=Result(tricks_taken=10),
      ),
    ),
    matchpoints=matchpoints,
    matchpoint_top=top,
    our_pair=PairIdentity(number='3', side=our_side),
  )


def _summarize(
  *boards: Board,
  comparisons: Mapping[int, BoardComparison] | None = None,
  seating: Seating | None = None,
) -> SessionSummary:
  """The summary of some boards, with no double-dummy counts unless given."""
  return summarize(boards, comparisons or {}, seating)


def _make_seating(player_seats: Mapping[Side, Direction]) -> Seating:
  """A seating of `First Last` and `Partner Last`: `FL` and `PL`."""
  return Seating(
    player='First Last',
    partner='Partner Last',
    player_seats={
      side: PlayerSeat(seat=seat, source=SeatingSource.MANUAL)
      for side, seat in player_seats.items()
    },
  )


# --- grouping by role and seat ---


def test_a_board_we_declared_goes_under_the_seat_that_declared() -> None:
  summary = _summarize(_make_board(1, declarer=Direction.WEST))

  assert summary.declaring == {Direction.WEST: Totals(boards=1)}
  assert not summary.defending


def test_a_board_we_defended_goes_under_the_seat_that_led() -> None:
  # North declaring puts East, on North's left, on lead.
  summary = _summarize(_make_board(1, declarer=Direction.NORTH))

  assert summary.defending == {Direction.EAST: Totals(boards=1)}
  assert not summary.declaring


def test_the_players_are_every_seat_we_declared_or_led_from() -> None:
  summary = _summarize(
    # South declaring puts West on lead.
    _make_board(1, declarer=Direction.SOUTH),
    _make_board(2, declarer=Direction.EAST),
  )

  # With no seating, each seat stands in for a player, in the order they sit
  # round, however the boards fell.
  assert summary.players == ('E', 'W')


def test_a_passed_out_board_counts_only_toward_the_whole_session() -> None:
  passed_out = _make_board(2, declarer=Direction.EAST).model_copy(
    update={'outcome': Outcome(raw='---', resolution=Passout())}
  )

  summary = _summarize(_make_board(1, declarer=Direction.EAST), passed_out)

  # No declarer means no seat of ours to put it under.
  assert summary.unplaced == 1
  assert summary.whole_session.boards == 2
  assert summary.declaring == {Direction.EAST: Totals(boards=1)}


# --- grouping by player, through a seating ---


def test_a_seating_names_the_player_in_the_seat_that_declared() -> None:
  summary = _summarize(
    _make_board(1, declarer=Direction.EAST),
    seating=_make_seating({Side.EAST_WEST: Direction.EAST}),
  )

  assert summary.declaring == {'FL': Totals(boards=1)}


def test_a_seating_names_the_partner_in_the_seat_that_led() -> None:
  # South declaring puts West, the partner's seat here, on lead.
  summary = _summarize(
    _make_board(1, declarer=Direction.SOUTH),
    seating=_make_seating({Side.EAST_WEST: Direction.EAST}),
  )

  assert summary.defending == {'PL': Totals(boards=1)}


def test_one_player_s_boards_from_both_directions_are_one_group() -> None:
  summary = _summarize(
    _make_board(1, declarer=Direction.EAST),
    _make_board(2, declarer=Direction.NORTH, our_side=Side.NORTH_SOUTH),
    seating=_make_seating(
      {Side.EAST_WEST: Direction.EAST, Side.NORTH_SOUTH: Direction.NORTH}
    ),
  )

  # The player sat East for one board and North for the other.
  assert summary.declaring == {'FL': Totals(boards=2)}


def test_a_direction_the_seating_does_not_cover_stays_under_its_seat() -> None:
  summary = _summarize(
    _make_board(1, declarer=Direction.NORTH, our_side=Side.NORTH_SOUTH),
    seating=_make_seating({Side.EAST_WEST: Direction.EAST}),
  )

  assert summary.declaring == {'N': Totals(boards=1)}


def test_the_partner_comes_before_the_player() -> None:
  summary = _summarize(
    _make_board(1, declarer=Direction.EAST),
    _make_board(2, declarer=Direction.WEST),
    seating=_make_seating({Side.EAST_WEST: Direction.EAST}),
  )

  # However the boards fell: the player declared first here. The transcript is
  # written for the partner, whose results come first.
  assert summary.players == ('PL', 'FL')


# --- matchpoints ---


def test_the_percentage_is_the_matchpoints_over_the_sum_of_tops() -> None:
  summary = _summarize(
    _make_board(1, declarer=Direction.EAST, matchpoints=6, top=8),
    _make_board(2, declarer=Direction.EAST, matchpoints=2, top=8),
  )

  # Eight of a possible sixteen.
  assert summary.whole_session.percentage == 50


def test_a_bottom_board_is_scored_rather_than_left_out() -> None:
  summary = _summarize(
    _make_board(1, declarer=Direction.EAST, matchpoints=0, top=8)
  )

  assert summary.whole_session.scored == 1
  assert summary.whole_session.percentage == 0


def test_a_board_with_no_top_sits_out_of_the_matchpoints() -> None:
  summary = _summarize(
    _make_board(1, declarer=Direction.EAST, matchpoints=6, top=8),
    _make_board(2, declarer=Direction.EAST, matchpoints=2),
  )

  assert summary.whole_session.boards == 2
  assert summary.whole_session.scored == 1
  assert summary.whole_session.percentage == 75


def test_a_group_nothing_scored_has_no_percentage() -> None:
  summary = _summarize(_make_board(1, declarer=Direction.EAST))

  assert summary.whole_session.percentage is None


# --- the tops ---


def test_a_board_played_fewer_times_brings_a_top_of_its_own() -> None:
  summary = _summarize(
    _make_board(1, declarer=Direction.EAST, top=8),
    _make_board(2, declarer=Direction.EAST, top=7),
  )

  assert summary.tops == (Decimal(7), Decimal(8))


# --- the double-dummy counts ---


def test_the_counts_total_across_a_role() -> None:
  summary = _summarize(
    _make_board(1, declarer=Direction.EAST),
    _make_board(2, declarer=Direction.WEST),
    comparisons={
      1: BoardComparison(whole_deal=1, after_lead=-1),
      2: BoardComparison(whole_deal=2, after_lead=0),
    },
  )

  assert summary.declaring_total == Totals(
    boards=2, compared=2, whole_deal=3, after_lead=-1
  )


def test_a_board_carrying_only_one_count_sits_out_of_the_counts() -> None:
  summary = _summarize(
    _make_board(1, declarer=Direction.EAST),
    comparisons={1: BoardComparison(whole_deal=1, after_lead=None)},
  )

  # Totalling the two counts over different boards would leave them
  # incomparable, so the board sits out of both rather than one.
  assert summary.whole_session == Totals(boards=1)
