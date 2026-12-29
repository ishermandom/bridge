# Copyright 2026 Ilya Sherman (ishermandom@)
# SPDX-License-Identifier: MIT
"""Tests for reading a digitized session back as plain text.

Rendering is pure, so every test here builds its session in memory and asserts
on the lines that come out. Most assert on one board's line alone, which
`_board_line` picks out of a one-board transcript — the marks a call or a
contract cell carries are what those tests are about, not the summary or the
tables around them.

The command is the exception, and it reads real files under `tmp_path`: what it
is for is finding records on disk, so a stream would test something else.
"""

import datetime
import re
from collections.abc import Callable, Sequence
from pathlib import Path

import pytest

from session_analysis.enums import (
  AnnouncementType,
  CallKind,
  Direction,
  IssueSeverity,
  Penalty,
  Rank,
  SeatingSource,
  Side,
  Strain,
  Suit,
  Vulnerability,
)
from session_analysis.models import (
  Announcement,
  AuctionEntry,
  Board,
  BoardNumber,
  Call,
  CaptureReference,
  Card,
  Contract,
  Deal,
  Issue,
  Lead,
  Outcome,
  PairIdentity,
  Passout,
  PlayedContract,
  PlayerSeat,
  Result,
  Schedule,
  Seating,
  Session,
  SolvedDoubleDummyTricks,
)
from session_analysis.private_paths import PrivateTree
from session_analysis.testing import provenance
from session_analysis.testing.deals import a_deal_the_lead_decides
from session_analysis.unreviewed.configuration import (
  Configuration,
  ConfigurationError,
  TranscriptPreferences,
  TranscriptSettings,
)
from session_analysis.unreviewed.transcript import (
  main,
  preferences_for,
  render_session,
  transcript_of,
)
from session_analysis.unreviewed.transcript_layout import Table, as_plain_text

# Every part a transcript can hold, the boards in their sections. The tests use
# these preferences unless they are about leaving something out.
_EVERY_PART = TranscriptPreferences(
  splits_boards_by_player=True,
  shows_error_lines=True,
  shows_could_have_table=True,
)

# As little as a transcript can hold, for telling a partner's own preferences
# from the default ones.
_FEWEST_PARTS = TranscriptPreferences(
  splits_boards_by_player=False,
  shows_error_lines=False,
  shows_could_have_table=False,
)


def _make_number(number: int) -> BoardNumber:
  """A board-number cell that parsed.

  The transcript reads the number alone, so the dealer and vulnerability the
  number also fixes are left at a constant rather than computed.
  """
  return BoardNumber(
    raw=str(number),
    schedule=Schedule(
      number=number,
      dealer=Direction.NORTH,
      vulnerability=Vulnerability.NONE,
    ),
  )


def _make_bid(
  level: int,
  strain: Strain,
  *,
  by_opponents: bool = False,
  alerted: bool = False,
  flagged_for_discussion: bool = False,
  announcement: Announcement | None = None,
) -> AuctionEntry:
  """A bid that parsed, carrying whatever marks the sheet put on it."""
  return AuctionEntry(
    raw=f'{level}{strain}',
    by_opponents=by_opponents,
    alerted=alerted,
    flagged_for_discussion=flagged_for_discussion,
    call=Call(
      kind=CallKind.BID,
      level=level,
      strain=strain,
      announcement=announcement,
    ),
  )


def _make_call(kind: CallKind, *, by_opponents: bool = False) -> AuctionEntry:
  """A pass, double, or redouble that parsed."""
  return AuctionEntry(
    raw=kind.value, by_opponents=by_opponents, call=Call(kind=kind)
  )


def _make_unread_call(raw: str) -> AuctionEntry:
  """A token the parser could not understand, as the sheet wrote it."""
  return AuctionEntry(
    raw=raw,
    issues=(
      Issue(
        code='unparseable_call',
        severity=IssueSeverity.HIGH,
        message=f'could not parse call: {raw!r}',
      ),
    ),
  )


def _make_outcome(
  *,
  level: int,
  strain: Strain,
  declarer: Direction,
  tricks_taken: int,
  penalty: Penalty = Penalty.NONE,
  flagged_for_discussion: bool = False,
) -> Outcome:
  """A contract cell that parsed into a contract and its result."""
  return Outcome(
    raw=f'{level}{strain}{declarer}',
    resolution=PlayedContract(
      contract=Contract(
        level=level, strain=strain, declarer=declarer, penalty=penalty
      ),
      result=Result(tricks_taken=tricks_taken),
    ),
    flagged_for_discussion=flagged_for_discussion,
  )


def _make_unread_outcome(raw: str) -> Outcome:
  """A contract cell the parser could not understand."""
  return Outcome(
    raw=raw,
    issues=(
      Issue(
        code='unparseable_contract',
        severity=IssueSeverity.HIGH,
        message=f'could not parse contract: {raw!r}',
      ),
    ),
  )


def _make_lead(rank: Rank, suit: Suit) -> Lead:
  """An opening-lead cell that parsed into a card."""
  return Lead(raw=f'{rank}{suit}', card=Card(rank=rank, suit=suit))


def _make_board(
  number: int = 5,
  *,
  auction: Sequence[AuctionEntry] = (),
  outcome: Outcome | None = None,
  opening_lead: Lead | None = None,
  matchpoints: float | None = None,
  top: float | None = None,
  our_side: Side | None = None,
  deal: Deal | None = None,
  table: SolvedDoubleDummyTricks | None = None,
) -> Board:
  """A board carrying only the cells a test is asserting on.

  `our_side` fills the pair reconciliation would have placed us as, which the
  double-dummy column needs to tell a board we declared from one we defended. It
  stays absent for the tests about the rest of the line.
  """
  return Board(
    number=_make_number(number),
    auction=tuple(auction),
    outcome=outcome,
    opening_lead=opening_lead,
    matchpoints=matchpoints,
    matchpoint_top=top,
    our_pair=PairIdentity(number='3', side=our_side) if our_side else None,
    deal=deal,
    solved_double_dummy_tricks=table,
  )


def _make_session(
  *boards: Board,
  event: str = 'Monday Pairs',
  date: datetime.date | None = datetime.date(2026, 6, 29),
  session_key: str | None = 'pabc-mon-2026-06-29',
  travellers: Sequence[CaptureReference] = (
    CaptureReference(path='club/D260629M.pbn'),
  ),
  seating: Seating | None = None,
) -> Session:
  """A digitized session, with stand-in provenance nothing here reads.

  It names a traveller by default, as a reconciled session does, so that the
  header's no-traveller caveat stays out of the way of every test that is about
  something else. The tests about the caveat pass their own.
  """
  return Session(
    session_key=session_key,
    event=event,
    date=date,
    source=provenance.sheet_source(travellers=travellers),
    boards=boards,
    seating=seating,
  )


def _make_table(
  *, declarer: Direction, strain: Strain, tricks: int
) -> SolvedDoubleDummyTricks:
  """A solved table whose one cell under test holds `tricks`.

  A solved table states all twenty cells, so the nineteen no test asserts on are
  filled with zero rather than left out.
  """
  table = {seat: dict.fromkeys(Strain, 0) for seat in Direction}
  table[declarer][strain] = tricks
  return table


def _board_line(board: Board, *, shows_call_annotations: bool = False) -> str:
  """The one board line a single-board session renders to."""
  return _first_board_line(
    _make_session(board), shows_call_annotations=shows_call_annotations
  )


def _board_table_lines(
  session: Session,
  *,
  preferences: TranscriptPreferences = _EVERY_PART,
  shows_call_annotations: bool = False,
) -> list[str]:
  """The lines of the transcript's table of boards, in plain text.

  The table is found among the transcript's blocks as the one allowing notes
  between its rows, rather than by the lines around it: the summary above it and
  the could-have table below it both come and go with the session.
  """
  table = next(
    block
    for block in transcript_of(
      session, preferences, shows_call_annotations=shows_call_annotations
    )
    if isinstance(block, Table) and block.allows_notes_between_rows
  )
  return list(as_plain_text([table]))


def _first_board_line(
  session: Session, *, shows_call_annotations: bool = False
) -> str:
  """The first board's line — the only one, in the sessions built here.

  A board's line is the one kind of line in the table that opens on a cell and
  goes on past it: a section heading has no tab in it, and the top over the
  matchpoints opens on empty cells. Matching the `#` a board line usually opens
  with would not do, since a board number that did not parse writes its
  transcription there instead.
  """
  return next(
    line
    for line in _board_table_lines(
      session, shows_call_annotations=shows_call_annotations
    )
    if '\t' in line and not line.startswith('\t')
  )


def _lines_of(session: Session) -> str:
  """The whole transcript, as one string, for asserting on a run of lines."""
  return '\n'.join(render_session(session, _EVERY_PART))


# --- the auction, in the sheet's own marks ---


def test_a_bid_is_written_as_its_level_and_strain() -> None:
  board = _make_board(auction=[_make_bid(2, Strain.HEARTS)])

  assert '2H' in _board_line(board)


def test_a_notrump_bid_writes_its_strain_as_one_letter() -> None:
  board = _make_board(auction=[_make_bid(1, Strain.NOTRUMP)])

  # The canonical strain is `NT`; the sheet writes the `N` alone.
  assert _board_line(board) == '#5\t1N'


def test_a_circled_call_is_written_in_parentheses() -> None:
  board = _make_board(
    auction=[
      _make_bid(1, Strain.CLUBS),
      _make_bid(1, Strain.DIAMONDS, by_opponents=True),
    ]
  )

  assert '1C (1D)' in _board_line(board)


def test_a_double_and_redouble_are_spelled_out() -> None:
  board = _make_board(
    auction=[_make_call(CallKind.DOUBLE), _make_call(CallKind.REDOUBLE)]
  )

  assert 'DBL RDBL' in _board_line(board)


def test_a_pass_is_left_out() -> None:
  board = _make_board(
    auction=[
      _make_call(CallKind.PASS),
      _make_bid(1, Strain.CLUBS),
      _make_call(CallKind.PASS, by_opponents=True),
      _make_bid(1, Strain.SPADES),
    ]
  )

  assert _board_line(board) == '#5\t1C 1S'


def test_an_alerted_call_is_written_without_its_alert_mark() -> None:
  board = _make_board(
    auction=[
      _make_bid(1, Strain.CLUBS),
      _make_bid(2, Strain.HEARTS, alerted=True),
      _make_bid(3, Strain.CLUBS),
    ]
  )

  assert '1C 2H 3C' in _board_line(board)


def test_a_call_that_did_not_parse_shows_its_transcription() -> None:
  board = _make_board(
    auction=[_make_bid(1, Strain.CLUBS), _make_unread_call('2Q')]
  )

  assert '1C ?2Q?' in _board_line(board)


def test_a_circled_call_that_did_not_parse_keeps_both_marks() -> None:
  entry = _make_unread_call('2Q').model_copy(update={'by_opponents': True})
  board = _make_board(auction=[entry])

  assert '(?2Q?)' in _board_line(board)


def test_a_boxed_call_is_written_without_its_box() -> None:
  board = _make_board(
    auction=[
      _make_bid(1, Strain.CLUBS),
      _make_bid(2, Strain.NOTRUMP, flagged_for_discussion=True),
      _make_bid(3, Strain.CLUBS),
    ]
  )

  assert '1C 2N 3C' in _board_line(board)


# --- the auction with its calls' annotations ---


def test_call_annotations_write_an_alerted_call_s_mark() -> None:
  board = _make_board(
    auction=[
      _make_bid(1, Strain.CLUBS),
      _make_bid(2, Strain.HEARTS, alerted=True),
      _make_bid(3, Strain.CLUBS),
    ]
  )

  assert '1C 2H! 3C' in _board_line(board, shows_call_annotations=True)


@pytest.mark.parametrize(
  ('announcement', 'expected'),
  [
    (
      Announcement(
        raw='h',
        type=AnnouncementType.ARTIFICIAL_SUIT,
        shown_strain=Strain.HEARTS,
      ),
      '2D_H',
    ),
    (
      Announcement(
        raw='5',
        type=AnnouncementType.MIN_SUIT_LENGTH,
        suit=Suit.DIAMONDS,
        minimum_length=5,
      ),
      '2D_5',
    ),
    (Announcement(raw='F', type=AnnouncementType.FORCING), '2D_F'),
    (Announcement(raw='SF', type=AnnouncementType.SEMI_FORCING), '2D_SF'),
    (
      Announcement(
        raw='_2^0',
        type=AnnouncementType.NT_RANGE,
        minimum_points=10,
        maximum_points=12,
      ),
      '2D^0_2',
    ),
    (
      Announcement(
        raw='^4+_6',
        type=AnnouncementType.NT_RANGE,
        minimum_points=14,
        minimum_points_is_soft=True,
        maximum_points=16,
      ),
      '2D^4+_6',
    ),
    # A form the parser did not recognize stands as transcribed, its lone
    # subscript's `_` restored and a superscript form's markers kept.
    (Announcement(raw='xyz', type=AnnouncementType.OTHER), '2D_xyz'),
    (Announcement(raw='^9', type=AnnouncementType.OTHER), '2D^9'),
  ],
)
def test_call_annotations_spell_an_announcement_in_the_sheet_s_marks(
  announcement: Announcement, expected: str
) -> None:
  board = _make_board(
    auction=[_make_bid(2, Strain.DIAMONDS, announcement=announcement)]
  )

  assert _board_line(board, shows_call_annotations=True) == f'#5\t{expected}'


def test_call_annotations_write_an_announcement_before_the_alert_mark() -> None:
  shown_hearts = Announcement(
    raw='H', type=AnnouncementType.ARTIFICIAL_SUIT, shown_strain=Strain.HEARTS
  )
  board = _make_board(
    auction=[
      _make_bid(2, Strain.DIAMONDS, alerted=True, announcement=shown_hearts)
    ]
  )

  # The order the parser reads back, so the line could be read in again.
  assert _board_line(board, shows_call_annotations=True) == '#5\t2D_H!'


def test_call_annotations_go_inside_an_opponent_s_parentheses() -> None:
  board = _make_board(
    auction=[_make_bid(3, Strain.CLUBS, by_opponents=True, alerted=True)]
  )

  assert _board_line(board, shows_call_annotations=True) == '#5\t(3C!)'


def test_call_annotations_leave_an_unread_call_s_transcription_alone() -> None:
  entry = _make_unread_call('2Q!').model_copy(update={'alerted': True})
  board = _make_board(auction=[entry])

  # The transcription already carries the mark, so it is not written twice.
  assert _board_line(board, shows_call_annotations=True) == '#5\t?2Q!?'


def test_call_annotations_still_leave_an_alerted_pass_out() -> None:
  alerted_pass = _make_call(CallKind.PASS).model_copy(update={'alerted': True})
  board = _make_board(auction=[_make_bid(1, Strain.CLUBS), alerted_pass])

  assert _board_line(board, shows_call_annotations=True) == '#5\t1C'


def test_call_annotations_write_an_annotated_final_bid_apart() -> None:
  board = _make_board(
    auction=[
      _make_bid(1, Strain.NOTRUMP, by_opponents=True),
      _make_bid(2, Strain.DIAMONDS, alerted=True),
    ],
    outcome=_make_outcome(
      level=2, strain=Strain.DIAMONDS, declarer=Direction.SOUTH, tricks_taken=8
    ),
  )

  # Run together, the alert mark would sit inside the contract: `2D!S+2`.
  assert _board_line(board, shows_call_annotations=True) == (
    '#5\t(1N) 2D! 2DS+2'
  )


def test_call_annotations_still_run_a_bare_final_bid_into_the_contract() -> (
  None
):
  board = _make_board(
    auction=[
      _make_bid(1, Strain.CLUBS, alerted=True),
      _make_bid(1, Strain.HEARTS, by_opponents=True),
      _make_bid(4, Strain.SPADES),
    ],
    outcome=_make_outcome(
      level=4, strain=Strain.SPADES, declarer=Direction.NORTH, tricks_taken=10
    ),
  )

  assert _board_line(board, shows_call_annotations=True) == (
    '#5\t1C! (1H) 4SN+4'
  )


# --- the contract cell ---


def test_a_contract_that_came_home_counts_tricks_beyond_book() -> None:
  board = _make_board(
    outcome=_make_outcome(
      level=4, strain=Strain.CLUBS, declarer=Direction.WEST, tricks_taken=10
    )
  )

  # Ten tricks is book plus four, which is 4C making exactly.
  assert '4CW+4' in _board_line(board)


def test_an_overtrick_raises_the_count_beyond_book() -> None:
  board = _make_board(
    outcome=_make_outcome(
      level=4, strain=Strain.SPADES, declarer=Direction.NORTH, tricks_taken=12
    )
  )

  assert '4SN+6' in _board_line(board)


def test_a_notrump_contract_writes_its_strain_as_one_letter() -> None:
  board = _make_board(
    outcome=_make_outcome(
      level=3, strain=Strain.NOTRUMP, declarer=Direction.SOUTH, tricks_taken=9
    )
  )

  # One character wide is what keeps the declarer legible after the strain, and
  # nine tricks is book plus three, which is 3NT making exactly.
  assert '3NS+3' in _board_line(board)


def test_a_contract_that_failed_counts_the_tricks_it_fell_short() -> None:
  board = _make_board(
    outcome=_make_outcome(
      level=6, strain=Strain.HEARTS, declarer=Direction.WEST, tricks_taken=11
    )
  )

  # A minus sign rather than a hyphen, as wide as a made contract's plus.
  assert '6HW\N{MINUS SIGN}1' in _board_line(board)


def test_a_doubled_contract_trails_one_mark() -> None:
  board = _make_board(
    outcome=_make_outcome(
      level=2,
      strain=Strain.SPADES,
      declarer=Direction.SOUTH,
      tricks_taken=7,
      penalty=Penalty.DOUBLED,
    )
  )

  assert '2S*S\N{MINUS SIGN}1' in _board_line(board)


def test_a_redoubled_contract_trails_two_marks() -> None:
  board = _make_board(
    outcome=_make_outcome(
      level=2,
      strain=Strain.SPADES,
      declarer=Direction.SOUTH,
      tricks_taken=8,
      penalty=Penalty.REDOUBLED,
    )
  )

  assert '2S**S+2' in _board_line(board)


def test_a_boxed_contract_is_written_without_its_box() -> None:
  board = _make_board(
    outcome=_make_outcome(
      level=4,
      strain=Strain.HEARTS,
      declarer=Direction.WEST,
      tricks_taken=10,
      flagged_for_discussion=True,
    )
  )

  # Matched as a whole cell, since a bracketed [4HW+4] would contain it too.
  assert '4HW+4' in _board_line(board).split()


def test_a_passed_out_board_says_so() -> None:
  board = _make_board(outcome=Outcome(raw='---', resolution=Passout()))

  assert 'PASSED OUT' in _board_line(board)


def test_a_contract_cell_that_did_not_parse_shows_its_transcription() -> None:
  board = _make_board(outcome=_make_unread_outcome('4H W'))

  assert '?4H W?' in _board_line(board)


# --- the auction running into the contract cell ---


def test_an_auction_ending_in_the_contract_runs_into_it() -> None:
  board = _make_board(
    auction=[_make_bid(1, Strain.NOTRUMP), _make_bid(3, Strain.NOTRUMP)],
    outcome=_make_outcome(
      level=3, strain=Strain.NOTRUMP, declarer=Direction.SOUTH, tricks_taken=9
    ),
  )

  # The final bid already says `3N`, so the cell adds only declarer and result.
  assert _board_line(board) == '#5\t1N 3NS+3'


def test_a_pass_before_the_final_bid_is_left_out() -> None:
  board = _make_board(
    auction=[
      _make_bid(1, Strain.HEARTS),
      _make_call(CallKind.PASS, by_opponents=True),
      _make_bid(4, Strain.HEARTS),
    ],
    outcome=_make_outcome(
      level=4, strain=Strain.HEARTS, declarer=Direction.WEST, tricks_taken=10
    ),
  )

  assert _board_line(board) == '#5\t1H 4HW+4'


def test_a_passed_out_board_writes_none_of_its_passes() -> None:
  board = _make_board(
    auction=[_make_call(CallKind.PASS)] * 4,
    outcome=Outcome(raw='---', resolution=Passout()),
  )

  assert _board_line(board) == '#5\tPASSED OUT'


def test_an_opponents_final_bid_keeps_its_parentheses() -> None:
  board = _make_board(
    auction=[
      _make_bid(4, Strain.SPADES),
      _make_bid(5, Strain.CLUBS, by_opponents=True),
    ],
    outcome=_make_outcome(
      level=5, strain=Strain.CLUBS, declarer=Direction.NORTH, tricks_taken=10
    ),
  )

  assert _board_line(board) == '#5\t4S (5C)N\N{MINUS SIGN}1'


def test_a_final_double_is_carried_by_the_contract_s_mark() -> None:
  board = _make_board(
    auction=[
      _make_bid(4, Strain.CLUBS),
      _make_call(CallKind.DOUBLE, by_opponents=True),
    ],
    outcome=_make_outcome(
      level=4,
      strain=Strain.CLUBS,
      declarer=Direction.EAST,
      tricks_taken=6,
      penalty=Penalty.DOUBLED,
    ),
  )

  assert _board_line(board) == '#5\t4C*E\N{MINUS SIGN}4'


def test_a_double_the_auction_left_unwritten_still_runs_in() -> None:
  board = _make_board(
    auction=[_make_bid(4, Strain.CLUBS)],
    outcome=_make_outcome(
      level=4,
      strain=Strain.CLUBS,
      declarer=Direction.EAST,
      tricks_taken=6,
      penalty=Penalty.DOUBLED,
    ),
  )

  assert _board_line(board) == '#5\t4C*E\N{MINUS SIGN}4'


def test_a_double_contradicting_the_contract_cell_writes_both_out() -> None:
  board = _make_board(
    auction=[
      _make_bid(4, Strain.CLUBS),
      _make_call(CallKind.DOUBLE, by_opponents=True),
    ],
    outcome=_make_outcome(
      level=4, strain=Strain.CLUBS, declarer=Direction.EAST, tricks_taken=10
    ),
  )

  # The auction shows a double the contract cell does not, and folding the two
  # together would hide which of them is wrong.
  assert _board_line(board) == '#5\t4C (DBL) 4CE+4'


def test_an_auction_ending_short_of_the_contract_writes_both_out() -> None:
  board = _make_board(
    auction=[_make_bid(1, Strain.CLUBS)],
    outcome=_make_outcome(
      level=4, strain=Strain.CLUBS, declarer=Direction.WEST, tricks_taken=10
    ),
  )

  assert _board_line(board) == '#5\t1C 4CW+4'


def test_an_unread_final_call_writes_both_out() -> None:
  board = _make_board(
    auction=[_make_bid(4, Strain.CLUBS), _make_unread_call('x?')],
    outcome=_make_outcome(
      level=4, strain=Strain.CLUBS, declarer=Direction.WEST, tricks_taken=10
    ),
  )

  # The unread call could itself have been a higher bid.
  assert _board_line(board) == '#5\t4C ?x?? 4CW+4'


# --- the opening lead ---


def test_the_lead_is_labelled_and_written_with_its_of() -> None:
  board = _make_board(opening_lead=_make_lead(Rank.NINE, Suit.HEARTS))

  # The label and the `o` are what keep a lead from reading as a bid.
  assert 'lead 9oH' in _board_line(board)


def test_a_led_ten_is_written_as_t() -> None:
  board = _make_board(opening_lead=_make_lead(Rank.TEN, Suit.SPADES))

  assert 'lead ToS' in _board_line(board)


def test_a_boxed_lead_is_written_without_its_box() -> None:
  lead = Lead(
    raw='[KoH]',
    card=Card(rank=Rank.KING, suit=Suit.HEARTS),
    flagged_for_discussion=True,
  )
  board = _make_board(opening_lead=lead)

  assert 'lead KoH' in _board_line(board)


def test_a_lead_that_did_not_parse_shows_its_transcription() -> None:
  lead = Lead(
    raw='10oX',
    issues=(
      Issue(
        code='unparseable_lead',
        severity=IssueSeverity.MEDIUM,
        message="could not parse opening lead: '10oX'",
      ),
    ),
  )
  board = _make_board(opening_lead=lead)

  assert 'lead ?10oX?' in _board_line(board)


def test_a_lead_struck_through_is_not_marked_as_unread() -> None:
  # A struck-through cell records that no lead was played, which the parser
  # resolves to no card and no issue — it is not something it failed to read.
  board = _make_board(opening_lead=Lead(raw='---'))

  assert 'lead ---' in _board_line(board)


def test_a_board_with_no_lead_recorded_shows_none() -> None:
  board = _make_board(auction=[_make_bid(1, Strain.CLUBS)])

  assert 'lead' not in _board_line(board)


# --- the board number and matchpoints ---


def test_a_board_number_leads_the_line() -> None:
  board = _make_board(7, auction=[_make_bid(1, Strain.CLUBS)])

  assert _board_line(board).startswith('#7\t')


def test_a_board_number_that_did_not_parse_shows_its_transcription() -> None:
  number = BoardNumber(
    raw='B',
    issues=(
      Issue(
        code='unparseable_board_number',
        severity=IssueSeverity.HIGH,
        message="could not parse board number: 'B'",
      ),
    ),
  )
  board = Board(number=number, auction=(_make_bid(1, Strain.CLUBS),))

  assert _board_line(board).startswith('?B?')


def test_matchpoints_drop_a_whole_score_s_trailing_zero() -> None:
  board = _make_board(matchpoints=6.0)

  assert '6 mps' in _board_line(board)


def test_matchpoints_keep_a_half_score() -> None:
  board = _make_board(matchpoints=4.5)

  assert '4.5 mps' in _board_line(board)


def test_a_bottom_board_shows_its_zero() -> None:
  # Zero matchpoints is a score, not an absent one, so it has to print.
  board = _make_board(matchpoints=0.0)

  assert '0 mps' in _board_line(board)


def test_a_board_no_traveller_has_reached_shows_no_matchpoints() -> None:
  board = _make_board(auction=[_make_bid(1, Strain.CLUBS)], matchpoints=None)

  assert 'mp' not in _board_line(board)


def test_matchpoints_are_followed_by_their_share_of_the_top() -> None:
  board = _make_board(matchpoints=3.5, top=9)

  # A count of mps, which reads as a score at a glance, then 3.5 of 9 as 38.9%,
  # shown to the whole percent.
  assert '3.5 mps (39%)' in _board_line(board)


def test_a_board_s_share_of_the_top_rounds_half_up() -> None:
  board = _make_board(matchpoints=1, top=8)

  # 1 of 8 is exactly 12.5%, which a reader rounding by hand calls 13%.
  assert '1 mp (13%)' in _board_line(board)


def test_a_board_without_a_top_shows_no_share() -> None:
  board = _make_board(matchpoints=4.5)

  assert _board_line(board).endswith('\t4.5 mps')


def test_a_single_matchpoint_is_singular() -> None:
  board = _make_board(matchpoints=1)

  assert _board_line(board).endswith('\t1 mp')


# --- the session header ---


def test_the_header_names_the_session_and_its_date() -> None:
  session = _make_session(_make_board(auction=[_make_bid(1, Strain.CLUBS)]))

  assert (
    next(iter(render_session(session, _EVERY_PART)))
    == 'Monday Pairs — 2026-06-29'
  )


def test_the_header_leaves_out_the_stored_key() -> None:
  session = _make_session(
    _make_board(auction=[_make_bid(1, Strain.CLUBS)]),
    session_key='pabc-mon-2026-06-29',
  )

  # The stored key names the same session as the event and date, so a session
  # with no recap to link has a header of one line.
  assert list(render_session(session, _EVERY_PART))[1] == ''


def test_a_date_the_footer_did_not_yield_says_so() -> None:
  session = _make_session(
    _make_board(auction=[_make_bid(1, Strain.CLUBS)]), date=None
  )

  assert (
    next(iter(render_session(session, _EVERY_PART)))
    == 'Monday Pairs — date not read'
  )


def test_the_header_links_each_recap_published_for_the_session() -> None:
  session = _make_session(
    _make_board(5, auction=[_make_bid(1, Strain.CLUBS)]),
    travellers=(
      CaptureReference(
        path='acbl_club/my.acbl.org/details/1.html',
        url='https://acbl.example.com/details/1',
      ),
      CaptureReference(
        path='club/gameresults2/R260629M.htm',
        url='https://club.example.com/R260629M.htm',
      ),
    ),
  )

  # In plain text, each address follows on a comment line of its own, and the
  # sites' names are left to the web page.
  assert list(render_session(session, _EVERY_PART))[:4] == [
    'Monday Pairs — 2026-06-29',
    'Recaps:',
    '- https://acbl.example.com/details/1',
    '- https://club.example.com/R260629M.htm',
  ]


def test_a_lone_recap_is_named_in_the_singular() -> None:
  session = _make_session(
    _make_board(5, auction=[_make_bid(1, Strain.CLUBS)]),
    travellers=(
      CaptureReference(
        path='acbl_tournament/live.acbl.org/1/summary.html',
        url='https://live.example.com/1/summary',
      ),
    ),
  )

  assert list(render_session(session, _EVERY_PART))[1:3] == [
    'Recap:',
    '- https://live.example.com/1/summary',
  ]


def test_the_club_s_deal_file_is_not_linked_as_a_recap() -> None:
  # The club publishes a PBN beside its HTML recap, for programs to read.
  session = _make_session(
    _make_board(5, auction=[_make_bid(1, Strain.CLUBS)]),
    travellers=(
      CaptureReference(
        path='club/gameresults2/D260629M.pbn',
        url='https://club.example.com/D260629M.pbn',
      ),
    ),
  )

  assert 'D260629M.pbn' not in _lines_of(session)


def test_a_recap_saved_by_hand_is_not_linked() -> None:
  session = _make_session(
    _make_board(5, auction=[_make_bid(1, Strain.CLUBS)]),
    travellers=(CaptureReference(path='club/R260629M.html'),),
  )

  assert 'Recap' not in _lines_of(session)


def test_the_page_links_each_recap_by_its_site_s_name(tmp_path: Path) -> None:
  record = _write_record(
    tmp_path,
    _make_session(
      _make_board(5, auction=[_make_bid(1, Strain.CLUBS)]),
      travellers=(
        CaptureReference(
          path='acbl_club/my.acbl.org/details/1.html',
          url='https://acbl.example.com/details/1',
        ),
        CaptureReference(
          path='club/gameresults2/R260629M.htm',
          url='https://club.example.com/R260629M.htm',
        ),
      ),
    ),
  )
  page = _page_of(record)
  acbl = '<a href="https://acbl.example.com/details/1">ACBL</a>'
  club = '<a href="https://club.example.com/R260629M.htm">club</a>'
  assert f'Recaps: {acbl}, {club}</p>' in page


# --- laying the boards out ---


def test_board_lines_with_no_link_run_with_nothing_between_them() -> None:
  session = _make_session(
    _make_board(5, auction=[_make_bid(1, Strain.CLUBS)]),
    _make_board(6, auction=[_make_bid(1, Strain.HEARTS)]),
  )

  # Neither board has a deal to link to the solver, so no address comes between
  # their lines.
  assert '#5\t1C\n#6\t1H' in _lines_of(session)


def test_the_page_sets_the_boards_as_lines_and_the_rest_as_tables(
  tmp_path: Path,
) -> None:
  # Scored against a top, so that the summary's table and the could-have table
  # are on the page beside the boards' own.
  record = _write_record(
    tmp_path,
    _make_session(
      _make_board(
        5, auction=[_make_bid(1, Strain.CLUBS)], matchpoints=4.5, top=8
      ),
      _make_board(
        6, auction=[_make_bid(1, Strain.HEARTS)], matchpoints=2, top=8
      ),
    ),
  )
  page = _page_of(record)
  # Lines, so that a partner replying can write notes between the boards: one
  # for each board, and one for the top above them.
  assert page.count('line-height: 1.4') == 3
  assert '>#5</span>' in page
  assert '>#6</span>' in page
  # The summary's table and the could-have table.
  assert page.count('<table') == 2


def test_the_page_draws_the_contract_bold_after_a_plain_auction(
  tmp_path: Path,
) -> None:
  board = _make_board(
    auction=[
      _make_bid(4, Strain.SPADES),
      _make_bid(5, Strain.CLUBS, by_opponents=True),
    ],
    outcome=_make_outcome(
      level=5, strain=Strain.CLUBS, declarer=Direction.NORTH, tricks_taken=10
    ),
  )

  page = _page_of(_write_record(tmp_path, _make_session(board)))

  # The auction's final bid is bold along with what the contract cell adds.
  assert (
    '4S <span style="font-weight: bold; white-space: nowrap">'
    '(5C)N\N{MINUS SIGN}1</span>'
  ) in page


def test_the_page_draws_a_contract_written_apart_from_its_auction_bold(
  tmp_path: Path,
) -> None:
  # An auction that never reaches the contract, so the two are written out side
  # by side.
  board = _make_board(
    auction=[_make_bid(1, Strain.CLUBS)],
    outcome=_make_outcome(
      level=3, strain=Strain.NOTRUMP, declarer=Direction.SOUTH, tricks_taken=9
    ),
  )

  page = _page_of(_write_record(tmp_path, _make_session(board)))

  assert (
    '1C <span style="font-weight: bold; white-space: nowrap">3NS+3</span>'
  ) in page


def test_the_page_sets_the_lead_a_space_from_its_label(tmp_path: Path) -> None:
  board = _make_board(
    outcome=_make_outcome(
      level=3, strain=Strain.NOTRUMP, declarer=Direction.SOUTH, tricks_taken=9
    ),
    opening_lead=_make_lead(Rank.TWO, Suit.SPADES),
  )

  page = _page_of(_write_record(tmp_path, _make_session(board)))

  # Non-breaking, so that the label never ends a line apart from its card.
  assert 'lead\N{NO-BREAK SPACE}2oS' in page


def test_the_page_holds_every_auction_to_one_width(tmp_path: Path) -> None:
  board = _make_board(
    outcome=_make_outcome(
      level=3, strain=Strain.NOTRUMP, declarer=Direction.SOUTH, tricks_taken=9
    ),
  )

  page = _page_of(_write_record(tmp_path, _make_session(board)))

  # So that the lead starts at one place on every line, however long the auction
  # before it.
  assert 'width: 16.75em">' in page


def test_the_page_keeps_a_score_s_words_together(tmp_path: Path) -> None:
  board = _make_board(matchpoints=3.5, top=9)

  page = _page_of(_write_record(tmp_path, _make_session(board)))

  # Joined by non-breaking spaces.
  assert '3.5\N{NO-BREAK SPACE}mps\N{NO-BREAK SPACE}' in page


def test_the_page_mutes_a_board_s_share_of_the_top(tmp_path: Path) -> None:
  board = _make_board(matchpoints=3.5, top=9)

  page = _page_of(_write_record(tmp_path, _make_session(board)))

  assert '<span style="color: #767676">(39%)</span>' in page


def test_the_page_draws_a_gain_blue_and_a_loss_red(tmp_path: Path) -> None:
  # In `a_deal_the_lead_decides`, a spade lead leaves South thirteen tricks
  # against the table's nine, so eleven taken fills both counts.
  board = _make_board(
    outcome=_make_outcome(
      level=3, strain=Strain.NOTRUMP, declarer=Direction.SOUTH, tricks_taken=11
    ),
    opening_lead=_make_lead(Rank.TWO, Suit.SPADES),
    matchpoints=4.5,
    our_side=Side.NORTH_SOUTH,
    deal=a_deal_the_lead_decides(),
    table=_make_table(
      declarer=Direction.SOUTH, strain=Strain.NOTRUMP, tricks=9
    ),
  )

  page = _page_of(_write_record(tmp_path, _make_session(board)))

  separator = (
    '\N{NO-BREAK SPACE}' * 2
    + '<span style="color: #767676">\N{MIDDLE DOT}</span>\N{NO-BREAK SPACE} '
  )
  # Colored whole, label and value alike, a loss with a minus sign as wide as a
  # gain's plus.
  assert f'{separator}<span style="color: #2d74d8">DD+2</span>' in page
  assert (
    f'{separator}<span style="color: #d73c36">PLAY\N{MINUS SIGN}2</span>'
  ) in page


def test_the_page_draws_a_section_heading_bold_and_larger(
  tmp_path: Path,
) -> None:
  # East declared, so the board falls in the section `E declaring`.
  board = _make_board(
    outcome=_make_outcome(
      level=4, strain=Strain.SPADES, declarer=Direction.EAST, tricks_taken=10
    ),
    our_side=Side.EAST_WEST,
  )

  page = _page_of(_write_record(tmp_path, _make_session(board)))

  assert (
    '<span style="font-weight: bold; white-space: nowrap; font-size: 1.4em; '
    'color: #5e789c; '
    'font-variant: all-small-caps; letter-spacing: 0.04em">'
    'E declaring</span>'
  ) in page


def test_the_page_leaves_a_count_that_came_out_even_plain(
  tmp_path: Path,
) -> None:
  # Ten tricks taken, where best play by both sides yields ten.
  board = _make_board(
    outcome=_make_outcome(
      level=4, strain=Strain.SPADES, declarer=Direction.NORTH, tricks_taken=10
    ),
    our_side=Side.NORTH_SOUTH,
    table=_make_table(
      declarer=Direction.NORTH, strain=Strain.SPADES, tricks=10
    ),
  )

  page = _page_of(_write_record(tmp_path, _make_session(board)))

  separator = (
    '\N{NO-BREAK SPACE}' * 2
    + '<span style="color: #767676">\N{MIDDLE DOT}</span>\N{NO-BREAK SPACE} '
  )
  # With no emphasis of its own: an even board went neither way.
  assert f'{separator}DD+0' in page


def test_a_row_carrying_only_its_number_is_not_transcribed() -> None:
  # The last rows of a sheet are often numbered and never reached.
  played = _make_board(5, auction=[_make_bid(1, Strain.CLUBS)])
  unreached = _make_board(6)
  session = _make_session(played, unreached)

  assert '#6' not in _lines_of(session)


def test_a_board_scored_but_otherwise_unrecorded_is_transcribed() -> None:
  session = _make_session(_make_board(6, matchpoints=4.5))

  assert '#6\t\t\t4.5 mps' in _lines_of(session)


def test_a_session_whose_every_row_was_blank_says_so() -> None:
  session = _make_session(Board(number=BoardNumber(raw='')))

  assert (
    list(render_session(session, _EVERY_PART))[-1]
    == 'This session recorded no boards.'
  )


def test_a_line_carries_no_trailing_whitespace() -> None:
  session = _make_session(_make_board(5, auction=[_make_bid(1, Strain.CLUBS)]))

  assert [
    line
    for line in render_session(session, _EVERY_PART)
    if line != line.rstrip()
  ] == []


# --- links to the solver ---


def test_a_board_with_a_deal_is_followed_by_its_solver_link() -> None:
  # West, on lead against South, holds the two of spades.
  session = _make_session(
    _make_board(
      5,
      outcome=_make_outcome(
        level=3,
        strain=Strain.NOTRUMP,
        declarer=Direction.SOUTH,
        tricks_taken=9,
      ),
      opening_lead=_make_lead(Rank.TWO, Suit.SPADES),
      deal=a_deal_the_lead_decides(),
    )
  )

  # `_make_number` fixes North as dealer and nobody vulnerable.
  assert (
    '#5\t3NS+3\tlead 2oS\n'
    '- https://dds.bridgewebs.com/bsol_standalone/ddummy.htm?board=5&dealer=N'
    '&vul=None&north=AKQJ..AKQJ.AKQJT&east=76.8765432.76.43'
    '&south=T98.T9.T98.98765&west=5432.AKQJ.5432.2'
    '&contract=3NT&declarer=S&leadcard=2S'
  ) in _lines_of(session)


def test_the_page_links_a_board_s_number_to_the_solver(
  tmp_path: Path,
) -> None:
  record = _write_record(
    tmp_path,
    _make_session(
      _make_board(
        5,
        auction=[_make_bid(1, Strain.CLUBS)],
        deal=a_deal_the_lead_decides(),
      )
    ),
  )
  page = _page_of(record)
  # The number itself is the link, so the line reads as it did without one.
  assert (
    '><a href="https://dds.bridgewebs.com/bsol_standalone/ddummy.htm'
    '?board=5&amp;dealer=N&amp;'
  ) in page
  assert '>#5</a>' in page


# --- the result against the double dummy ---


def _comparison_line(
  *,
  we_declared: bool,
  tricks_taken: int,
  double_dummy_tricks: int,
  declarer: Direction = Direction.NORTH,
  strain: Strain = Strain.SPADES,
  deal: Deal | None = None,
  opening_lead: Lead | None = None,
) -> str:
  """The board line for one board, set against a stated double-dummy count.

  Only the board number and the level the contract was bid to are fixed, since
  no assertion here turns on either. The seat and strain carry defaults for the
  same reason, and are worth passing whenever a deal is passed too: a deal
  solves for a particular declarer in a particular strain, so those three go
  together.

  `deal` and `opening_lead` are what the `PLAY` column needs. Given no deal,
  only the `DD` column, read from the board's table, can answer.
  """
  declaring_side = (
    Side.NORTH_SOUTH if declarer in Side.NORTH_SOUTH.seats else Side.EAST_WEST
  )
  defending_side = (
    Side.EAST_WEST if declaring_side is Side.NORTH_SOUTH else Side.NORTH_SOUTH
  )
  session = _make_session(
    _make_board(
      5,
      outcome=_make_outcome(
        level=4,
        strain=strain,
        declarer=declarer,
        tricks_taken=tricks_taken,
      ),
      opening_lead=opening_lead,
      our_side=declaring_side if we_declared else defending_side,
      deal=deal,
      table=_make_table(
        declarer=declarer, strain=strain, tricks=double_dummy_tricks
      ),
    )
  )
  return _first_board_line(session)


def test_a_board_that_went_our_way_shows_a_positive_count() -> None:
  # We declared and took ten tricks where best play by both sides yields nine.
  line = _comparison_line(
    we_declared=True, tricks_taken=10, double_dummy_tricks=9
  )

  assert 'DD+1' in line


def test_a_board_that_went_against_us_shows_a_negative_count() -> None:
  line = _comparison_line(
    we_declared=True, tricks_taken=8, double_dummy_tricks=10
  )

  # A minus sign rather than a hyphen, as wide as a gain's plus.
  assert 'DD\N{MINUS SIGN}2' in line


def test_a_board_we_defended_counts_the_shortfall_our_way() -> None:
  # The same board as above, defended rather than declared: the declarer fell
  # two short of the count, which is two tricks our way and so reads as a gain.
  line = _comparison_line(
    we_declared=False, tricks_taken=8, double_dummy_tricks=10
  )

  assert 'DD+2' in line


def test_a_result_matching_the_double_dummy_carries_a_signed_zero() -> None:
  line = _comparison_line(
    we_declared=True, tricks_taken=9, double_dummy_tricks=9
  )

  # A board that came out exactly even is a comparison, not an empty column, so
  # it is written with its sign like every other value.
  assert 'DD+0' in line


def test_a_board_carrying_no_table_is_not_compared() -> None:
  # No traveller reached the board, so reconciliation wrote no table onto it.
  session = _make_session(
    _make_board(
      5,
      outcome=_make_outcome(
        level=4, strain=Strain.CLUBS, declarer=Direction.WEST, tricks_taken=10
      ),
      our_side=Side.EAST_WEST,
    )
  )

  assert 'DD' not in _first_board_line(session)


def test_the_play_column_is_solved_rather_than_read_from_the_table() -> None:
  # In `a_deal_the_lead_decides`, South is held to nine by a heart lead and
  # takes thirteen against anything else — so the table's nine and the thirteen
  # a spade leaves are both true of this one board, and neither is invented.
  line = _comparison_line(
    we_declared=True,
    declarer=Direction.SOUTH,
    strain=Strain.NOTRUMP,
    tricks_taken=11,
    double_dummy_tricks=9,
    deal=a_deal_the_lead_decides(),
    opening_lead=_make_lead(Rank.TWO, Suit.SPADES),
  )

  # Eleven tricks against the table's nine is two our way; against the thirteen
  # the spade lead left standing, two against us. One number cannot be both, so
  # a `PLAY` quietly reusing the table would fail here.
  assert 'DD+2' in line
  assert 'PLAY\N{MINUS SIGN}2' in line


def test_the_play_column_stands_empty_without_a_deal_to_solve() -> None:
  line = _comparison_line(
    we_declared=True,
    declarer=Direction.SOUTH,
    strain=Strain.NOTRUMP,
    tricks_taken=11,
    double_dummy_tricks=9,
    opening_lead=_make_lead(Rank.TWO, Suit.SPADES),
  )

  # The board's table still answers; the count after the lead cannot, with no
  # deal on the board to solve.
  assert 'DD+2' in line
  assert 'PLAY' not in line


def test_a_lead_of_ours_that_cost_tricks_gets_a_comment_on_the_safe_ones() -> (
  None
):
  # In `a_deal_the_lead_decides`, every heart West holds keeps South to nine in
  # notrump, and the spade West led gave South all thirteen.
  board = _make_board(
    outcome=_make_outcome(
      level=3, strain=Strain.NOTRUMP, declarer=Direction.SOUTH, tricks_taken=13
    ),
    opening_lead=_make_lead(Rank.TWO, Suit.SPADES),
    our_side=Side.EAST_WEST,
    deal=a_deal_the_lead_decides(),
    table=_make_table(
      declarer=Direction.SOUTH, strain=Strain.NOTRUMP, tricks=9
    ),
  )

  session = _make_session(board)

  lines = _board_table_lines(session)
  under_board = lines[lines.index(_first_board_line(session)) + 1 :]
  # The solver link's address comes first, then the safe leads.
  assert under_board[1] == '- DD lead: any heart'


def test_a_costly_lead_by_the_opponents_gets_no_comment() -> None:
  # The board above, declared by us: the costly lead was not ours to fix.
  board = _make_board(
    outcome=_make_outcome(
      level=3, strain=Strain.NOTRUMP, declarer=Direction.SOUTH, tricks_taken=13
    ),
    opening_lead=_make_lead(Rank.TWO, Suit.SPADES),
    our_side=Side.NORTH_SOUTH,
    deal=a_deal_the_lead_decides(),
    table=_make_table(
      declarer=Direction.SOUTH, strain=Strain.NOTRUMP, tricks=9
    ),
  )

  lines = render_session(_make_session(board), _EVERY_PART)

  assert not [line for line in lines if 'DD lead' in line]


def test_a_blank_line_closes_off_a_board_s_comments() -> None:
  # Board 5's spade lead cost tricks, as above; board 6 is a plain board after
  # it.
  costly_lead = _make_board(
    5,
    outcome=_make_outcome(
      level=3, strain=Strain.NOTRUMP, declarer=Direction.SOUTH, tricks_taken=13
    ),
    opening_lead=_make_lead(Rank.TWO, Suit.SPADES),
    our_side=Side.EAST_WEST,
    deal=a_deal_the_lead_decides(),
    table=_make_table(
      declarer=Direction.SOUTH, strain=Strain.NOTRUMP, tricks=9
    ),
  )
  # Led by West too, so that it follows in the same section.
  plain = _make_board(
    6,
    outcome=_make_outcome(
      level=3, strain=Strain.NOTRUMP, declarer=Direction.SOUTH, tricks_taken=9
    ),
    our_side=Side.EAST_WEST,
  )

  lines = list(render_session(_make_session(costly_lead, plain), _EVERY_PART))

  comment = lines.index('- DD lead: any heart')
  assert lines[comment + 1] == ''
  assert lines[comment + 2].startswith('#6\t')


def test_a_comment_ending_the_boards_is_followed_by_no_extra_blank() -> None:
  board = _make_board(
    outcome=_make_outcome(
      level=3, strain=Strain.NOTRUMP, declarer=Direction.SOUTH, tricks_taken=13
    ),
    opening_lead=_make_lead(Rank.TWO, Suit.SPADES),
    our_side=Side.EAST_WEST,
    deal=a_deal_the_lead_decides(),
    table=_make_table(
      declarer=Direction.SOUTH, strain=Strain.NOTRUMP, tricks=9
    ),
  )

  lines = list(render_session(_make_session(board), _EVERY_PART))

  # With no matchpoints there is no could-have table below the boards, so the
  # comment is the transcript's last line: no blank row trails it.
  assert lines[-1] == '- DD lead: any heart'


def test_a_session_no_traveller_has_reached_says_so() -> None:
  session = _make_session(
    _make_board(5, auction=[_make_bid(1, Strain.CLUBS)]), travellers=()
  )

  assert [
    line
    for line in render_session(session, _EVERY_PART)
    if 'No traveller' in line
  ] == ['No traveller has reached this session; nothing to compare against.']


def test_a_session_a_traveller_has_reached_carries_no_caveat() -> None:
  session = _make_session(_make_board(5, auction=[_make_bid(1, Strain.CLUBS)]))

  assert not [
    line
    for line in render_session(session, _EVERY_PART)
    if 'No traveller' in line
  ]


def test_a_session_that_recorded_nothing_carries_no_caveat() -> None:
  session = _make_session(Board(number=BoardNumber(raw='')), travellers=())

  # There was nothing to compare in the first place, so the absence of a
  # traveller is not something a reader of this session needs to be told.
  assert not [
    line
    for line in render_session(session, _EVERY_PART)
    if 'No traveller' in line
  ]


# --- the board sections ---


def _make_placed_board(
  number: int, *, declarer: Direction, our_side: Side = Side.EAST_WEST
) -> Board:
  """A board we sat `our_side` on, played in four spades by `declarer`."""
  return _make_board(
    number,
    outcome=_make_outcome(
      level=4, strain=Strain.SPADES, declarer=declarer, tricks_taken=10
    ),
    our_side=our_side,
  )


def _first_cells_of_board_table(session: Session) -> list[str]:
  """Each line of the boards' table as far as its first tab.

  That is a heading, a board's number, or nothing for a blank line.
  """
  return [line.split('\t')[0] for line in _board_table_lines(session)]


def test_the_boards_follow_in_a_section_for_each_summary_row() -> None:
  # East declared board 1; South declared board 2, which put West on lead.
  session = _make_session(
    _make_placed_board(1, declarer=Direction.EAST),
    _make_placed_board(2, declarer=Direction.SOUTH),
  )

  assert _first_cells_of_board_table(session) == [
    'E declaring',
    '#1',
    '',
    'W on lead',
    '#2',
  ]


def test_a_board_no_section_takes_comes_last_under_other_hands() -> None:
  passed_out = _make_board(
    1,
    outcome=Outcome(raw='---', resolution=Passout()),
    our_side=Side.EAST_WEST,
  )
  session = _make_session(
    passed_out, _make_placed_board(2, declarer=Direction.EAST)
  )

  # Board 1 was played first, but no one of ours declared or led it.
  assert _first_cells_of_board_table(session) == [
    'E declaring',
    '#2',
    '',
    'Other hands',
    '#1',
  ]


def test_a_session_placing_no_board_has_no_headings() -> None:
  # Reconciliation never placed us, so no board has a section to go under.
  session = _make_session(_make_board(5, auction=[_make_bid(1, Strain.CLUBS)]))

  assert _first_cells_of_board_table(session) == ['#5']


def test_a_seating_heads_each_section_with_a_player_s_initials() -> None:
  seating = Seating(
    player='First Last',
    partner='Partner Last',
    player_seats={
      Side.EAST_WEST: PlayerSeat(
        seat=Direction.EAST, source=SeatingSource.MANUAL
      )
    },
  )
  session = _make_session(
    _make_placed_board(1, declarer=Direction.EAST),
    _make_placed_board(2, declarer=Direction.WEST),
    seating=seating,
  )

  headings = [
    cell
    for cell in _first_cells_of_board_table(session)
    if cell and not cell.startswith('#')
  ]
  # The partner's section comes first.
  assert headings == ['PL declaring', 'FL declaring']


def test_a_seating_names_each_player_s_error_line() -> None:
  seating = Seating(
    player='First Last',
    partner='Partner Last',
    player_seats={
      Side.EAST_WEST: PlayerSeat(
        seat=Direction.EAST, source=SeatingSource.MANUAL
      )
    },
  )
  session = _make_session(
    _make_placed_board(1, declarer=Direction.EAST),
    _make_placed_board(2, declarer=Direction.WEST),
    seating=seating,
  )

  lines = list(render_session(session, _EVERY_PART))

  assert [line for line in lines if line.endswith('error =')] == [
    'PL error =',
    'FL error =',
  ]


# --- the summary ---


def _make_scored_board(
  number: int, *, declarer: Direction, matchpoints: float | None, top: float
) -> Board:
  """A board we sat East-West on, played in four spades by `declarer`."""
  return _make_board(
    number,
    outcome=_make_outcome(
      level=4, strain=Strain.SPADES, declarer=declarer, tricks_taken=10
    ),
    matchpoints=matchpoints,
    top=top,
    our_side=Side.EAST_WEST,
  )


def test_the_summary_totals_each_role_then_each_seat_within_it() -> None:
  session = _make_session(
    _make_scored_board(1, declarer=Direction.EAST, matchpoints=6, top=8),
    # North declaring puts East on lead.
    _make_scored_board(2, declarer=Direction.NORTH, matchpoints=2, top=8),
    _make_scored_board(3, declarer=Direction.WEST, matchpoints=4, top=8),
  )

  lines = _lines_of(session)

  # Each board is scored out of eight: East declared six, led against two, and
  # West declared four.
  assert (
    '62.50%\tWe declared 2 hands\n'
    '  75.00%\t· E played 1\n'
    '  50.00%\t· W played 1\n'
    '\n'
    '25.00%\tWe defended 1 hand\n'
    '  25.00%\t· E on lead for 1\n'
    '\n'
    '50.00%\tNet, across 3 hands'
  ) in lines


def test_each_seat_of_ours_gets_a_line_for_its_errors() -> None:
  session = _make_session(
    _make_scored_board(1, declarer=Direction.EAST, matchpoints=6, top=8),
    _make_scored_board(2, declarer=Direction.WEST, matchpoints=2, top=8),
  )

  lines = _lines_of(session)

  assert 'E error =\nW error =' in lines


def test_the_summary_comes_under_its_heading() -> None:
  session = _make_session(
    _make_scored_board(1, declarer=Direction.EAST, matchpoints=6, top=8)
  )

  lines = list(render_session(session, _EVERY_PART))

  assert lines.index('Summary') < lines.index('E error =')


def test_a_session_with_nothing_to_summarize_has_no_summary_heading() -> None:
  # No matchpoints, no double-dummy counts, and no seat of ours to total under.
  session = _make_session(_make_board(5, auction=[_make_bid(1, Strain.CLUBS)]))

  assert 'Summary' not in list(render_session(session, _EVERY_PART))


def test_the_top_shares_the_first_heading_s_line() -> None:
  session = _make_session(
    _make_scored_board(1, declarer=Direction.EAST, matchpoints=6, top=8)
  )

  # Over the matchpoints, the fourth column.
  assert _board_table_lines(session)[0] == 'E declaring\t\t\tTOP=8 mps'


def test_a_later_heading_keeps_a_line_of_its_own() -> None:
  session = _make_session(
    _make_scored_board(1, declarer=Direction.EAST, matchpoints=6, top=8),
    # North declaring puts East on lead.
    _make_scored_board(2, declarer=Direction.NORTH, matchpoints=2, top=8),
  )

  assert 'E on lead' in _board_table_lines(session)


def test_with_no_heading_the_top_has_a_line_of_its_own() -> None:
  # Reconciliation never placed us, so no board has a section to go under.
  session = _make_session(_make_board(5, matchpoints=4, top=8))

  assert _board_table_lines(session)[0] == '\t\t\tTOP=8 mps'


def test_the_page_sets_the_top_apart_from_the_summary_above(
  tmp_path: Path,
) -> None:
  session = _make_session(
    _make_scored_board(1, declarer=Direction.EAST, matchpoints=6, top=8)
  )

  page = _page_of(_write_record(tmp_path, session))

  # A line of the boards' own, with a gap above it.
  label = page.index('TOP=8')
  top_line = page[page.rindex('<div', 0, label) : label]
  assert 'line-height: 1.4; margin-top: 1.4em">' in top_line


def test_the_page_sets_the_top_in_italics(tmp_path: Path) -> None:
  session = _make_session(
    _make_scored_board(1, declarer=Direction.EAST, matchpoints=6, top=8)
  )

  page = _page_of(_write_record(tmp_path, session))

  assert '<span style="font-style: italic">TOP=8 mps</span>' in page


def test_a_percentage_rounds_a_half_up() -> None:
  session = _make_session(
    _make_scored_board(1, declarer=Direction.EAST, matchpoints=17, top=32)
  )

  lines = _lines_of(session)

  # 17 of 32 is exactly 53.125%, which a reader rounding by hand calls 53.13%.
  assert '53.13%\tNet, across 1 hand' in lines


def test_a_session_without_matchpoints_has_no_matchpoint_column() -> None:
  # The deal and its solved table give the board both double-dummy counts, as a
  # teams game's traveller does, and nothing scores it in matchpoints.
  session = _make_session(
    _make_board(
      5,
      outcome=_make_outcome(
        level=3,
        strain=Strain.NOTRUMP,
        declarer=Direction.SOUTH,
        tricks_taken=11,
      ),
      opening_lead=_make_lead(Rank.TWO, Suit.SPADES),
      our_side=Side.NORTH_SOUTH,
      deal=a_deal_the_lead_decides(),
      table=_make_table(
        declarer=Direction.SOUTH, strain=Strain.NOTRUMP, tricks=9
      ),
    )
  )

  lines = _lines_of(session)

  # Eleven tricks against the table's nine, and against the thirteen the spade
  # lead left standing.
  assert 'DD+2\tPLAY\N{MINUS SIGN}2\tNet, across 1 hand' in lines
  assert '%' not in lines


def test_a_board_left_out_of_the_matchpoints_is_noted() -> None:
  session = _make_session(
    _make_scored_board(1, declarer=Direction.EAST, matchpoints=6, top=8),
    _make_scored_board(2, declarer=Direction.EAST, matchpoints=None, top=8),
  )

  lines = _lines_of(session)

  assert (
    '(1 hand had no matchpoints, or no top to score them against, and sat out '
    'of the percentages.)'
  ) in lines


def test_the_page_sets_the_summary_s_notes_in_italics(tmp_path: Path) -> None:
  session = _make_session(
    _make_scored_board(1, declarer=Direction.EAST, matchpoints=6, top=8),
    _make_scored_board(2, declarer=Direction.EAST, matchpoints=None, top=8),
  )

  page = _page_of(_write_record(tmp_path, session))

  assert '<span style="font-style: italic">(1 hand had no matchpoints' in page


# --- what the session could have scored ---


def test_the_could_have_table_comes_under_its_heading() -> None:
  session = _make_session(
    _make_scored_board(1, declarer=Direction.EAST, matchpoints=6, top=8)
  )

  lines = list(render_session(session, _EVERY_PART))

  heading = lines.index('What we could have done')
  assert lines[heading + 2].startswith('[place overall]')


def test_the_could_have_table_starts_each_board_at_its_actual_score() -> None:
  session = _make_session(
    _make_scored_board(1, declarer=Direction.EAST, matchpoints=6, top=8)
  )

  lines = _lines_of(session)

  assert (
    'Board\t\tBy\tActual\tCan Do\tAction\n1\t4♠E+4\tE\t6.00\t6.00'
  ) in lines


@pytest.mark.parametrize(
  ('penalty', 'contract'),
  [
    (Penalty.DOUBLED, '4♣XE\N{MINUS SIGN}4'),
    (Penalty.REDOUBLED, '4♣XXE\N{MINUS SIGN}4'),
  ],
)
def test_the_could_have_table_spells_a_doubling_in_letters(
  penalty: Penalty, contract: str
) -> None:
  board = _make_board(
    1,
    outcome=_make_outcome(
      level=4,
      strain=Strain.CLUBS,
      declarer=Direction.EAST,
      tricks_taken=6,
      penalty=penalty,
    ),
    matchpoints=0,
    top=8,
    our_side=Side.EAST_WEST,
  )

  lines = _lines_of(_make_session(board))

  assert f'1\t{contract}\tE\t0.00\t0.00' in lines


def test_the_could_have_table_names_a_declarer_of_ours_by_initials() -> None:
  seating = Seating(
    player='First Last',
    partner='Partner Last',
    player_seats={
      Side.EAST_WEST: PlayerSeat(
        seat=Direction.EAST, source=SeatingSource.MANUAL
      )
    },
  )
  session = _make_session(
    _make_scored_board(1, declarer=Direction.EAST, matchpoints=6, top=8),
    _make_scored_board(2, declarer=Direction.WEST, matchpoints=2, top=8),
    seating=seating,
  )

  lines = _lines_of(session)

  assert ('1\t4♠E+4\tFL\t6.00\t6.00\n2\t4♠W+4\tPL\t2.00\t2.00') in lines


def test_the_could_have_table_marks_a_board_an_opponent_declared() -> None:
  session = _make_session(
    _make_scored_board(1, declarer=Direction.SOUTH, matchpoints=6, top=8)
  )

  assert '1\t4♠S+4\t(opp)\t6.00\t6.00' in _lines_of(session)


def test_the_could_have_table_names_no_declarer_for_a_passed_out_board() -> (
  None
):
  passed_out = _make_board(
    1,
    outcome=Outcome(raw='---', resolution=Passout()),
    matchpoints=4,
    top=8,
    our_side=Side.EAST_WEST,
  )

  lines = _lines_of(_make_session(passed_out))

  assert '1\tPASSED OUT\t\t4.00\t4.00' in lines


@pytest.mark.parametrize(
  ('strain', 'symbol', 'is_red'),
  [
    (Strain.CLUBS, '♣', False),
    (Strain.DIAMONDS, '♦', True),
    (Strain.HEARTS, '♥', True),
    (Strain.SPADES, '♠', False),
  ],
)
def test_the_page_colors_the_red_suits_of_the_could_have_contracts(
  tmp_path: Path, strain: Strain, symbol: str, is_red: bool
) -> None:
  board = _make_board(
    1,
    outcome=_make_outcome(
      level=4, strain=strain, declarer=Direction.EAST, tricks_taken=10
    ),
    matchpoints=6,
    top=8,
    our_side=Side.EAST_WEST,
  )

  page = _page_of(_write_record(tmp_path, _make_session(board)))

  suit = re.search(f'<span style="([^"]*)">{symbol}</span>', page)
  assert suit
  # A black suit states no color, and so takes the color of the text.
  assert ('color: #d73c36' in suit.group(1)) == is_red


def test_the_page_sets_a_doubling_right_after_the_bid(tmp_path: Path) -> None:
  doubled = _make_board(
    1,
    outcome=_make_outcome(
      level=5,
      strain=Strain.SPADES,
      declarer=Direction.EAST,
      tricks_taken=9,
      penalty=Penalty.DOUBLED,
    ),
    matchpoints=0,
    top=8,
    our_side=Side.EAST_WEST,
  )

  page = _page_of(_write_record(tmp_path, _make_session(doubled)))

  # The `X` shares the bid's part, so no gap comes between them.
  assert '♠</span>X</span>' in page


def test_the_could_have_table_closes_on_the_session_average() -> None:
  session = _make_session(
    _make_scored_board(1, declarer=Direction.EAST, matchpoints=6, top=8),
    _make_scored_board(2, declarer=Direction.EAST, matchpoints=2, top=8),
  )

  lines = _lines_of(session)

  # Both columns start equal, so the two averages do too.
  assert lines.endswith('\tAVERAGE\t\t50.00%\t50.00%')


def test_the_could_have_table_leaves_its_standing_for_the_reader() -> None:
  session = _make_session(
    _make_scored_board(1, declarer=Direction.EAST, matchpoints=6, top=8)
  )

  lines = _lines_of(session)

  assert (
    '[place overall] and [place in strat] earning [points] masterpoints'
  ) in lines


def test_a_session_without_matchpoints_has_no_could_have_table() -> None:
  session = _make_session(_make_board(5, auction=[_make_bid(1, Strain.CLUBS)]))

  assert 'Can Do' not in _lines_of(session)


# --- each partner's preferences ---


def _make_seated_session() -> Session:
  """First Last declares board 1 and Partner Last board 2, both scored.

  Split into sections, the partner's board 2 comes before board 1.
  """
  seating = Seating(
    player='First Last',
    partner='Partner Last',
    player_seats={
      Side.EAST_WEST: PlayerSeat(
        seat=Direction.EAST, source=SeatingSource.MANUAL
      )
    },
  )
  return _make_session(
    _make_scored_board(1, declarer=Direction.EAST, matchpoints=6, top=8),
    _make_scored_board(2, declarer=Direction.WEST, matchpoints=2, top=8),
    seating=seating,
  )


def test_boards_left_unsplit_run_in_the_sheet_s_order() -> None:
  preferences = TranscriptPreferences(
    splits_boards_by_player=False,
    shows_error_lines=True,
    shows_could_have_table=True,
  )

  lines = _board_table_lines(_make_seated_session(), preferences=preferences)

  # The first line is the top over the matchpoints, with no heading beside it.
  assert [line.split('\t')[0] for line in lines] == ['', '#1', '#2']


def test_a_transcript_can_leave_out_the_error_lines() -> None:
  preferences = TranscriptPreferences(
    splits_boards_by_player=True,
    shows_error_lines=False,
    shows_could_have_table=True,
  )

  lines = list(render_session(_make_seated_session(), preferences))

  assert not [line for line in lines if line.endswith('error =')]
  # The rest of the summary stays, under its heading.
  assert 'Summary' in lines
  assert '50.00%\tNet, across 2 hands' in lines


def test_a_transcript_can_leave_out_the_could_have_table() -> None:
  preferences = TranscriptPreferences(
    splits_boards_by_player=True,
    shows_error_lines=True,
    shows_could_have_table=False,
  )

  lines = list(render_session(_make_seated_session(), preferences))

  assert 'What we could have done' not in lines
  # The transcript ends on the last of the boards.
  assert lines[-1].startswith('#1')


def _make_configuration(settings: TranscriptSettings) -> Configuration:
  """The configuration of a player named First Last."""
  return Configuration(
    player_name='First Last',
    acbl_player_number='0000000',
    transcripts=settings,
  )


def _make_session_named(*names: str) -> Session:
  """A session of one board, whose traveller prints our pair as `names`."""
  board = _make_board(5, auction=[_make_bid(1, Strain.CLUBS)])
  our_pair = PairIdentity(number='3', side=Side.EAST_WEST, names=names)
  return _make_session(board.model_copy(update={'our_pair': our_pair}))


def test_a_partner_with_preferences_of_their_own_gets_them() -> None:
  settings = TranscriptSettings(
    default=_EVERY_PART, partners={'Partner Surname': _FEWEST_PARTS}
  )
  session = _make_session_named('First Last', 'Partner Surname')

  assert (
    preferences_for(session, _make_configuration(settings)) == _FEWEST_PARTS
  )


def test_a_partner_printed_by_surname_alone_is_still_recognized() -> None:
  settings = TranscriptSettings(
    default=_EVERY_PART, partners={'Partner Surname': _FEWEST_PARTS}
  )
  session = _make_session_named('Last', 'Surname')

  assert (
    preferences_for(session, _make_configuration(settings)) == _FEWEST_PARTS
  )


def test_a_partner_sharing_the_player_s_surname_is_not_matched_on_it() -> None:
  settings = TranscriptSettings(
    default=_EVERY_PART, partners={'Partner Last': _FEWEST_PARTS}
  )
  # The bare `Last` is First Last, playing with someone else.
  session = _make_session_named('Last', 'Other')

  assert preferences_for(session, _make_configuration(settings)) == _EVERY_PART


def test_any_other_partner_gets_the_default_preferences() -> None:
  settings = TranscriptSettings(
    default=_EVERY_PART, partners={'Partner Surname': _FEWEST_PARTS}
  )
  session = _make_session_named('First Last', 'Other Player')

  assert preferences_for(session, _make_configuration(settings)) == _EVERY_PART


def test_a_session_naming_no_partner_gets_the_default_preferences() -> None:
  settings = TranscriptSettings(
    default=_EVERY_PART, partners={'Partner Surname': _FEWEST_PARTS}
  )
  session = _make_session(_make_board(5))

  assert preferences_for(session, _make_configuration(settings)) == _EVERY_PART


# --- the command ---


def _write_record(directory: Path, session: Session) -> Path:
  """A session record on disk, named as the pipeline names one."""
  record = directory / f'{session.session_key}.json'
  record.write_text(session.model_dump_json())
  return record


def _refuse_page(path: Path, page: str) -> None:
  """The page writer for tests that expect no page: any page is a failure."""
  raise AssertionError(f'wrote an unexpected page to {path}')


def _run_command(
  arguments: Sequence[str],
  *,
  settings: TranscriptSettings | None = None,
  write_page: Callable[[Path, str], None] = _refuse_page,
) -> int:
  """The command's exit status, run with a stand-in tree and configuration.

  Every partner gets every part of a transcript unless `settings` says
  otherwise.
  """
  configuration = _make_configuration(
    settings or TranscriptSettings(default=_EVERY_PART, partners={})
  )
  return main(
    arguments,
    find_private_tree=lambda: PrivateTree(Path('private')),
    load_configuration=lambda tree: configuration,
    write_page=write_page,
  )


def _page_of(record: Path) -> str:
  """The one page `--page` makes of `record`, captured rather than written."""
  pages: dict[Path, str] = {}
  _run_command([str(record), '--page'], write_page=pages.__setitem__)
  [page] = pages.values()
  return page


def test_the_command_transcribes_a_record_it_is_given(
  tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  session = _make_session(
    _make_board(
      5,
      auction=[_make_bid(4, Strain.CLUBS)],
      outcome=_make_outcome(
        level=4, strain=Strain.CLUBS, declarer=Direction.WEST, tricks_taken=10
      ),
    )
  )
  record = _write_record(tmp_path, session)

  status = _run_command([str(record)])

  assert status == 0
  assert '#5\t4CW+4' in capsys.readouterr().out


def test_the_command_writes_call_annotations_when_asked(
  tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  session = _make_session(
    _make_board(5, auction=[_make_bid(3, Strain.CLUBS, alerted=True)])
  )
  record = _write_record(tmp_path, session)

  _run_command([str(record), '--call-annotations'])

  assert '#5\t3C!' in capsys.readouterr().out


def test_the_command_transcribes_each_session_as_its_partner_prefers(
  tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  settings = TranscriptSettings(
    default=_EVERY_PART, partners={'Partner Surname': _FEWEST_PARTS}
  )
  record = _write_record(
    tmp_path, _make_session_named('First Last', 'Partner Surname')
  )

  _run_command([str(record)], settings=settings)

  output = capsys.readouterr().out
  assert '#5' in output
  assert 'error =' not in output


def test_the_command_stops_at_a_configuration_it_cannot_read(
  tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  record = _write_record(tmp_path, _make_session(_make_board()))

  def unreadable(tree: PrivateTree) -> Configuration:
    raise ConfigurationError('the configuration states no transcripts')

  status = main(
    [str(record)],
    find_private_tree=lambda: PrivateTree(Path('private')),
    load_configuration=unreadable,
  )

  captured = capsys.readouterr()
  assert status == 1
  assert not captured.out
  assert 'states no transcripts' in captured.err


def test_the_command_separates_two_records_with_a_blank_line(
  tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  first = _write_record(
    tmp_path, _make_session(_make_board(), session_key='pabc-mon-2026-06-29')
  )
  second = _write_record(
    tmp_path, _make_session(_make_board(), session_key='pabc-mon-2026-07-06')
  )

  _run_command([str(first), str(second)])

  assert '\n\nMonday Pairs' in capsys.readouterr().out


def test_the_command_reports_a_record_that_holds_no_session(
  tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  record = tmp_path / 'broken.json'
  record.write_text('{"event": "Monday Pairs"}')

  status = _run_command([str(record)])

  captured = capsys.readouterr()
  assert status == 1
  assert not captured.out
  assert 'no session record' in captured.err


def test_the_command_transcribes_the_records_it_can_read(
  tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  broken = tmp_path / 'broken.json'
  broken.write_text('{"event": "Monday Pairs"}')
  readable = _write_record(
    tmp_path,
    _make_session(_make_board(5, auction=[_make_bid(1, Strain.CLUBS)])),
  )

  status = _run_command([str(broken), str(readable)])

  captured = capsys.readouterr()
  # One unreadable record costs its own transcript, not the run's.
  assert status == 1
  assert '#5' in captured.out


def test_the_command_writes_a_page_beside_the_plain_text(
  tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  record = _write_record(
    tmp_path,
    _make_session(
      _make_board(5, auction=[_make_bid(1, Strain.CLUBS)]),
      session_key='pabc-mon-2026-06-29',
    ),
  )
  pages: dict[Path, str] = {}

  status = _run_command([str(record), '--page'], write_page=pages.__setitem__)

  assert status == 0
  # Named for its session, as the plain text transcript beside it is.
  path = Path('private/transcripts/pabc-mon-2026-06-29.html')
  assert list(pages) == [path]
  assert '<title>Monday Pairs — 2026-06-29</title>' in pages[path]
  assert '>#5' in pages[path]
  captured = capsys.readouterr()
  assert not captured.out
  assert str(path) in captured.err


def test_each_session_gets_a_page_of_its_own(tmp_path: Path) -> None:
  first = _write_record(
    tmp_path, _make_session(_make_board(), session_key='pabc-mon-2026-06-29')
  )
  second = _write_record(
    tmp_path, _make_session(_make_board(), session_key='pabc-mon-2026-07-06')
  )
  pages: dict[Path, str] = {}

  _run_command(
    [str(first), str(second), '--page'], write_page=pages.__setitem__
  )

  assert sorted(pages) == [
    Path('private/transcripts/pabc-mon-2026-06-29.html'),
    Path('private/transcripts/pabc-mon-2026-07-06.html'),
  ]


def test_the_command_stops_without_a_private_tree(
  tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  record = _write_record(tmp_path, _make_session(_make_board()))

  def no_private_tree() -> PrivateTree:
    raise RuntimeError('no bridge-private beside this checkout')

  status = main([str(record)], find_private_tree=no_private_tree)

  captured = capsys.readouterr()
  assert status == 1
  assert not captured.out
  assert 'private tree' in captured.err


def test_a_page_that_cannot_be_written_fails_the_run(
  tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  record = _write_record(tmp_path, _make_session(_make_board()))

  def unwritable(path: Path, page: str) -> None:
    raise PermissionError(f'{path} is read-only')

  status = _run_command([str(record), '--page'], write_page=unwritable)

  assert status == 1
  assert 'could not write' in capsys.readouterr().err
