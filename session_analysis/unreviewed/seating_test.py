# Copyright 2026 Ilya Sherman (ishermandom@)
# SPDX-License-Identifier: MIT
"""Tests for recording which of our players sat where, and naming us by it."""

from collections.abc import Sequence
from pathlib import Path

import pytest

from session_analysis.enums import Direction, SeatingSource, Side, Vulnerability
from session_analysis.models import (
  Board,
  BoardNumber,
  PairIdentity,
  PlayerSeat,
  Schedule,
  Seating,
  Session,
)
from session_analysis.testing import provenance
from session_analysis.unreviewed.seating import (
  SeatingError,
  main,
  name_for_seat,
  names_in_order,
  seating_from_shorthand,
)


def _make_board(
  number: int, *, names: Sequence[str], side: Side = Side.EAST_WEST
) -> Board:
  """A board reconciliation placed our pair on, under the names given."""
  return Board(
    number=BoardNumber(
      raw=str(number),
      schedule=Schedule(
        number=number,
        dealer=Direction.NORTH,
        vulnerability=Vulnerability.NONE,
      ),
    ),
    our_pair=PairIdentity(number='3', side=side, names=tuple(names)),
  )


def _make_session(*boards: Board) -> Session:
  """A digitized session holding the boards a test cares about."""
  return Session(
    session_key='pabc-mon-2026-06-29',
    event='Monday Pairs',
    source=provenance.sheet_source(),
    boards=boards,
  )


def _make_seating(
  player_seats: dict[Side, Direction],
  *,
  player: str = 'First Last',
  partner: str = 'Partner Last',
) -> Seating:
  """A seating given by hand, the player's seat in each direction named."""
  return Seating(
    player=player,
    partner=partner,
    player_seats={
      side: PlayerSeat(seat=seat, source=SeatingSource.MANUAL)
      for side, seat in player_seats.items()
    },
  )


# --- reading the player's shorthand ---


def test_two_letters_seat_the_player_in_each_direction() -> None:
  session = _make_session(_make_board(1, names=['First Last', 'Partner Last']))

  seating = seating_from_shorthand(session, 'NW', player_name='First Last')

  assert seating.player_seats == {
    Side.NORTH_SOUTH: PlayerSeat(
      seat=Direction.NORTH, source=SeatingSource.MANUAL
    ),
    Side.EAST_WEST: PlayerSeat(
      seat=Direction.WEST, source=SeatingSource.MANUAL
    ),
  }


def test_one_letter_speaks_for_one_direction_only() -> None:
  session = _make_session(_make_board(1, names=['First Last', 'Partner Last']))

  seating = seating_from_shorthand(session, 'e', player_name='First Last')

  # Lowercase reads as well as capitals.
  assert set(seating.player_seats) == {Side.EAST_WEST}


@pytest.mark.parametrize(
  ('shorthand', 'complaint'),
  [
    ('NX', 'not a seat'),
    ('NS', 'two seats'),
    ('', 'no seat'),
  ],
)
def test_a_shorthand_naming_anything_but_one_seat_a_direction_is_refused(
  shorthand: str, complaint: str
) -> None:
  session = _make_session(_make_board(1, names=['First Last', 'Partner Last']))

  with pytest.raises(SeatingError, match=complaint):
    seating_from_shorthand(session, shorthand, player_name='First Last')


# --- reading our names ---


def test_the_player_is_told_from_the_partner_by_the_configured_name() -> None:
  # The partner is listed first, and the configured name spelled differently.
  session = _make_session(_make_board(1, names=['Partner Last', 'First Last']))

  seating = seating_from_shorthand(session, 'E', player_name='first last')

  assert (seating.player, seating.partner) == ('First Last', 'Partner Last')


def test_each_name_keeps_its_fullest_spelling() -> None:
  # A club's board rows print surnames only; another source prints full names.
  session = _make_session(
    _make_board(1, names=['Last', 'Partner']),
    _make_board(2, names=['First Last', 'Pat Partner']),
  )

  seating = seating_from_shorthand(session, 'E', player_name='First Last')

  assert (seating.player, seating.partner) == ('First Last', 'Pat Partner')


def test_a_session_no_traveller_names_cannot_be_seated() -> None:
  session = _make_session(
    Board(number=BoardNumber(raw='1')),
  )

  with pytest.raises(SeatingError, match='reconcile'):
    seating_from_shorthand(session, 'E', player_name='First Last')


# --- naming whoever sat a seat ---


def test_the_player_s_seat_is_named_by_the_player_s_initials() -> None:
  seating = _make_seating({Side.EAST_WEST: Direction.EAST})

  assert name_for_seat(seating, Side.EAST_WEST, Direction.EAST) == 'FL'


def test_the_other_seat_of_the_direction_is_the_partner_s() -> None:
  seating = _make_seating({Side.EAST_WEST: Direction.EAST})

  assert name_for_seat(seating, Side.EAST_WEST, Direction.WEST) == 'PL'


def test_a_direction_the_seating_does_not_cover_is_named_by_its_seat() -> None:
  seating = _make_seating({Side.EAST_WEST: Direction.EAST})

  assert name_for_seat(seating, Side.NORTH_SOUTH, Direction.NORTH) == 'N'


def test_without_a_seating_every_seat_is_named_by_itself() -> None:
  assert name_for_seat(None, Side.EAST_WEST, Direction.EAST) == 'E'


def test_a_one_word_name_is_kept_whole() -> None:
  # A source that printed only surnames.
  seating = _make_seating(
    {Side.EAST_WEST: Direction.EAST}, player='Last', partner='Partner'
  )

  assert name_for_seat(seating, Side.EAST_WEST, Direction.EAST) == 'Last'


def test_partners_sharing_initials_are_named_in_full() -> None:
  seating = _make_seating(
    {Side.EAST_WEST: Direction.EAST}, player='First Last', partner='Fred Lee'
  )

  # `FL` would name either of them.
  assert name_for_seat(seating, Side.EAST_WEST, Direction.WEST) == 'Fred Lee'


def test_names_run_partner_player_then_the_seats_round_the_table() -> None:
  seating = _make_seating({Side.EAST_WEST: Direction.EAST})

  assert names_in_order(seating) == ('PL', 'FL', 'N', 'E', 'S', 'W')


# --- the command ---


def _write_record(directory: Path, session: Session) -> Path:
  """Store a session record where the command can be pointed at it."""
  record = directory / 'pabc-mon-2026-06-29.json'
  record.write_text(session.model_dump_json(indent=2) + '\n')
  return record


def test_the_command_writes_the_seating_into_the_record(tmp_path: Path) -> None:
  record = _write_record(
    tmp_path,
    _make_session(_make_board(1, names=['First Last', 'Partner Last'])),
  )

  status = main([str(record), 'NW'], find_player_name=lambda: 'First Last')

  seated = Session.model_validate_json(record.read_text())
  assert status == 0
  assert seated.seating == _make_seating(
    {Side.NORTH_SOUTH: Direction.NORTH, Side.EAST_WEST: Direction.WEST}
  )


def test_the_command_leaves_the_record_alone_given_a_bad_shorthand(
  tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  record = _write_record(
    tmp_path,
    _make_session(_make_board(1, names=['First Last', 'Partner Last'])),
  )
  before = record.read_text()

  status = main([str(record), 'NX'], find_player_name=lambda: 'First Last')

  assert status == 1
  assert record.read_text() == before
  assert 'not a seat' in capsys.readouterr().err


def test_the_command_names_boards_the_seating_does_not_cover(
  tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  record = _write_record(
    tmp_path,
    _make_session(
      _make_board(1, names=['First Last', 'Partner Last']),
      _make_board(
        2, names=['First Last', 'Partner Last'], side=Side.NORTH_SOUTH
      ),
    ),
  )

  # Only East-West is given, and board 2 was played North-South.
  status = main([str(record), 'E'], find_player_name=lambda: 'First Last')

  assert status == 0
  assert 'boards 2 ' in capsys.readouterr().err
