# Copyright 2026 Ilya Sherman (ishermandom@)
# SPDX-License-Identifier: MIT
"""Which of our two players sat where, and what a transcript calls each of us.

A transcript groups its boards by which of us declared or led. The sheet and the
travellers say which seat of ours that was, never which of us sat in it, so a
session record carries a `Seating`, which for now the player gives at review.
This module records one from the player's shorthand, and reads it back as the
short name a transcript calls each of us by: initials, or the bare seat where no
seating speaks for the direction our pair sat.

Run as a command, it writes a seating into a session record. For example:

```text
python -m session_analysis.unreviewed.seating RECORD NW
```

says the player sat North whenever our pair sat North-South, and West whenever
it sat East-West, so the partner sat South and East. A pair that kept one
direction all session needs only one letter.
"""

import argparse
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from session_analysis.enums import Direction, SeatingSource, Side
from session_analysis.models import PlayerSeat, Seating, Session
from session_analysis.private_paths import PrivateTree, discover_private_tree
from session_analysis.unreviewed import configuration, reconciliation


class SeatingError(Exception):
  """A seating that cannot be recorded, as given or for the session given."""


def seating_from_shorthand(
  session: Session, shorthand: str, *, player_name: str
) -> Seating:
  """The seating `shorthand` describes, our names read from the session.

  For example, `NW` seats the player North whenever our pair sat North-South and
  West whenever it sat East-West; `E` alone speaks for East-West only. Case does
  not matter.

  Args:
    session: the session being seated, whose travellers name our pair.
    shorthand: the player's own seat in each direction, one letter apiece.
    player_name: the configured player name, which tells the player's name
      from the partner's among the two our pair is printed with.

  Raises:
    SeatingError: the shorthand names anything but one seat per direction, or
      no traveller in the session names both of our players.
  """
  return Seating(
    player=_spelled_name(session, player_name=player_name, is_player=True),
    partner=_spelled_name(session, player_name=player_name, is_player=False),
    player_seats=_player_seats(shorthand),
  )


def name_for_seat(seating: Seating | None, side: Side, seat: Direction) -> str:
  """What a transcript calls whoever of us sat `seat`, our pair sitting `side`.

  For example, `FL` for a seat the seating gives to a player named `First Last`,
  and `E` for East where no seating speaks for East-West.
  """
  player_seat = seating.player_seats.get(side) if seating else None
  if not seating or not player_seat:
    return seat.value
  player_name, partner_name = _short_names(seating)
  return player_name if seat == player_seat.seat else partner_name


def names_in_order(seating: Seating | None) -> Sequence[str]:
  """Every name `name_for_seat` can give, in the order a summary lists us.

  The partner comes first, since the transcript is written for the partner to
  read, and the player second; then the seats round the table for any board no
  seating speaks for: `('PL', 'FL', 'N', 'E', 'S', 'W')`.
  """
  seats = tuple(seat.value for seat in Direction)
  if not seating:
    return seats
  player, partner = _short_names(seating)
  return (partner, player, *seats)


def _short_names(seating: Seating) -> tuple[str, str]:
  """The player's short name and the partner's, as the transcript writes them.

  Each is the initials of a name of two words or more, and a one-word name — a
  bare surname — as it stands. Two players sharing initials keep their names
  whole instead, since initials would no longer tell them apart.
  """
  player, partner = _initials(seating.player), _initials(seating.partner)
  if player == partner:
    return seating.player, seating.partner
  return player, partner


def _initials(name: str) -> str:
  """`FL` for `First Last`; a one-word name stays whole."""
  words = name.split()
  if len(words) < 2:
    return name
  return ''.join(word[0].upper() for word in words)


def _player_seats(shorthand: str) -> Mapping[Side, PlayerSeat]:
  """The player's seat in each direction the shorthand speaks for."""
  player_seats: dict[Side, PlayerSeat] = {}
  for letter in shorthand.strip().upper():
    try:
      seat = Direction(letter)
    except ValueError:
      raise SeatingError(
        f'{letter!r} in {shorthand!r} is not a seat; give one of N, E, S and W '
        f'for each direction our pair sat'
      ) from None
    side = next(side for side in Side if seat in side.seats)
    if side in player_seats:
      raise SeatingError(f'{shorthand!r} gives two seats for {side}')
    player_seats[side] = PlayerSeat(seat=seat, source=SeatingSource.MANUAL)
  if not player_seats:
    raise SeatingError('no seat given')
  return player_seats


def _spelled_name(
  session: Session, *, player_name: str, is_player: bool
) -> str:
  """The player's name or the partner's, as fully as any traveller spells it.

  Sources differ in how much of a name they print — a club's board rows only the
  surname, the ACBL's the full name — so the longest spelling is the fullest.
  """
  spellings = [
    name
    for board in session.boards
    if board.our_pair
    for name in board.our_pair.names
    if reconciliation.names_player(name, player_name=player_name) == is_player
  ]
  if not spellings:
    whose = 'the player' if is_player else 'the partner'
    raise SeatingError(
      f'no traveller in {session.session_key} names {whose} of our pair, '
      f'with {player_name!r} as the player; reconcile the session first'
    )
  return max(spellings, key=len)


def _uncovered_boards(session: Session) -> Sequence[int]:
  """Boards whose direction the session's seating does not speak for."""
  seating = session.seating
  return [
    board.number.schedule.number
    for board in session.boards
    if board.our_pair
    and board.number.schedule
    and not (seating and board.our_pair.side in seating.player_seats)
  ]


def _configured_player_name() -> str:
  """The player name the private tree's configuration states."""
  tree: PrivateTree = discover_private_tree()
  return configuration.load_configuration(tree).player_name


def main(
  argv: Sequence[str] | None = None,
  *,
  find_player_name: Callable[[], str] = _configured_player_name,
) -> int:
  """Record a seating in a session record, from the player's shorthand.

  Args:
    argv: the command line, without the program's name; `sys.argv`'s when None.
    find_player_name: gives the configured player name; injectable so tests
      never read the real configuration.

  Returns:
    The exit status: non-zero if the record could not be read, or the seating
    not recorded.
  """
  arguments = _parse_args(argv)
  record: Path = arguments.record
  try:
    session = Session.model_validate_json(record.read_text())
  except (OSError, ValueError) as error:
    print(f'could not read a session from {record}: {error}', file=sys.stderr)
    return 1

  try:
    player_name = find_player_name()
  except (
    configuration.ConfigurationError,
    FileNotFoundError,
    RuntimeError,
  ) as error:
    print(f'could not find the player name: {error}', file=sys.stderr)
    return 1

  try:
    seating = seating_from_shorthand(
      session, arguments.shorthand, player_name=player_name
    )
  except SeatingError as error:
    print(f'{record}: {error}', file=sys.stderr)
    return 1

  seated = session.model_copy(update={'seating': seating})
  record.write_text(seated.model_dump_json(indent=2) + '\n')
  seats = ', '.join(
    f'{player_seat.seat} when {side}'
    for side, player_seat in seating.player_seats.items()
  )
  print(f'{record}: {seating.player} sat {seats}; {seating.partner} opposite')

  # Worth saying, since such boards are grouped under their seats rather than
  # under either of us, which a reader would otherwise take for a mistake.
  uncovered = _uncovered_boards(seated)
  if uncovered:
    numbers = ', '.join(str(number) for number in uncovered)
    print(
      f'boards {numbers} sat in a direction the seating does not cover',
      file=sys.stderr,
    )
  return 0


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
  """Parse the command line: which record to seat, and how."""
  parser = argparse.ArgumentParser(
    description='Record which of our two players sat where in a session.'
  )
  parser.add_argument('record', type=Path, help='the session record to seat')
  parser.add_argument(
    'shorthand',
    help="the player's own seat in each direction our pair sat, such as NW",
  )
  return parser.parse_args(argv)


if __name__ == '__main__':
  sys.exit(main())
