# Copyright 2026 Ilya Sherman (ishermandom@)
# SPDX-License-Identifier: MIT
"""Reading a digitized session back, in the shorthand it was written in.

The pipeline stores each session as a JSON record, which a program reads easily
and a player does not. This module renders the record as a transcript for the
player: a summary of how the session went, a line per board, and a table for
working out what the session could have scored.

Its shape follows its use. The whole transcript is pasted into an email to a
partner, who replies with comments under the boards they concern, and the board
lines are pasted into a spreadsheet. Those two uses take two layouts, plain text
and the web page `--page` writes, and `transcript_layout` lays the one
transcript built here out either way.

The board lines are in the sheet's own notation, rather than a canonical prose
spelling. Whoever wrote the sheet already reads its shorthand fluently, so a
board comes back as they wrote it, here with its columns spaced for reading:

```text
#2    1C (2C) (2H) 3C (3H) DBL 4C*E+4    lead KoH    8 mps (89%)    DD+1    PLAY+1
```

Opponents' calls sit in parentheses, standing in for the circles the sheet draws
around them. The auction runs straight on into the contract cell: where its
final bid is the contract, the cell adds only what the bid leaves out — the
doubling, the declarer and the result — so a final double is written once, as
the contract's `*`. The result counts tricks beyond book, the convention spec.md
`#notation` settles. Passes are left out, even where the sheet writes them: with
every pass spelled out, a line grows too busy to scan.

The transcript leaves out two kinds of annotation that the record keeps. One is
for coming back to a board later: a circled board number, the notes column, and
a box around a call, the lead or the contract. The other explains a call's
meaning: an alert mark and a written announcement. That second kind is left out
only by default: `--call-annotations` writes each onto its call in the sheet's
own marks, so a forcing notrump reads `1N_F` and an alerted call `3C!`.

The board lines cannot show who sat where. They leave the passes out, so the
seat rotation cannot be replayed from them, and the circle convention stands in:
it says whether a call was ours or theirs. The session's seating says which of
us declared or led instead, and the short names `seating` gives — `FL` for a
player named First Last — label the summary's rows and the board sections'
headings. Where no seating speaks for the direction our pair sat, the seat
stands in for the player.

Each value is rendered from its parse rather than from the envelope's `raw`, so
one spelling reaches the reader however the sheet happened to write it — `x` and
`*` both arrive here as `DBL`, `1N` and `1NT` alike as `1N`. Where a parse
failed there is nothing to spell, and the raw transcription stands in its place,
wrapped in `?…?`: a call dropped for being unreadable would leave a line reading
as though the sheet had said nothing there.

Two last columns set each result beside what the deal allowed, from our own
side's point of view: `DD+1` says the board went a trick our way against what
best play by both sides yields, `DD-2` two tricks against us. Defending counts
the same way as declaring — the opponents held to a trick short of the count is
`DD+1`, exactly as our own declarer taking a trick more than the count is.

`PLAY` counts the same way but from the position the opening lead left, so it is
the play with the lead taken out of the reckoning, and the gap between the two
columns is what the lead itself was worth.

Which way that gap can run is fixed rather than free, for the reason
`double_dummy_comparison` argues. Declaring, `PLAY` never exceeds `DD`, so `DD+1
PLAY-1` is an opening lead that handed us two tricks, one of which the play gave
back. Defending, `PLAY` never falls below `DD`, so `DD-1 PLAY+1` is a lead of
ours that cost two tricks, of which the defense won one back — still a trick
down on what the deal offered, not recovered from.

Where a lead of ours cost tricks, a comment line under the board names the leads
that would have cost none, as a partner would say them: `- DD lead: any spade`.
`lead_spelling` says how a set of cards becomes that phrase.

Both counts rest on what reconciliation writes onto a board from its travellers:
the deal, and the double-dummy table solved from it when the capture was stored.
So both columns stand empty for a board no traveller reached, and are absent
altogether from a session none has reached — `double_dummy_comparison` carries
what their silences mean.

The page runs in parts, each under a heading of one style — slate small
capitals, a size up from the text — so that a reader skimming finds each part by
its heading alone. Under `Summary`, a line per player waits for that player's
own count of errors, and the matchpoints and both columns are totalled over the
groups `session_summary` defines, any caveats in italics beneath. The boards
follow in the same groups and order, each under a short heading. The first
heading shares its line with the top the boards were scored against, set in
italics over their column of matchpoints:

```text
PL declaring                                            TOP=5 mps
#1    (1D) 1H (2C) 3H (4D) 4H (5D) 5HE+5    lead AoC    5 mps (100%)    ...
#4    1S 2C 4SE-2                          lead 2oD    0 mps (0%)      ...
```

Within a section the boards keep their order, and a board no group takes —
passed out, say — follows under `Other hands`. Last, under `What we could have
done`, a table lists each board's contract, who declared it, and its score
twice, under `Actual` and `Can Do`, beside an empty `Action`, so that the reader
can fill in what a better action would have scored. The line above that table
leaves blanks, in square brackets, for where the better score would have placed.

A partner's transcripts can leave some of this out.
`configuration.TranscriptSettings` says, partner by partner, whether the lines
for counting errors and the table of what we could have done are there, and
whether the boards are split into sections or run in one list, in the sheet's
order.

Two kinds of link lead out to what the transcript cannot hold itself. A line
under the header links each recap published for the session — the ACBL's and the
club's own, whichever of them its travellers were fetched from. And each board's
number links to a double-dummy solver, set up on the board as the table played
it (`solver_links`). Plain text has nothing to click, so there each address goes
on a comment line under the line holding its link.
"""

import argparse
import dataclasses
import sys
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path, PurePosixPath

from session_analysis import notation, traveller_store
from session_analysis.enums import AnnouncementType, CallKind, Penalty, Strain
from session_analysis.models import (
  Announcement,
  AuctionEntry,
  Board,
  BoardNumber,
  Call,
  Contract,
  Lead,
  Outcome,
  Passout,
  PlayedContract,
  Seating,
  Session,
  Source,
)
from session_analysis.private_paths import PrivateTree, discover_private_tree
from session_analysis.travellers import TravellerSource
from session_analysis.unreviewed import (
  configuration,
  double_dummy_comparison,
  lead_spelling,
  reconciliation,
  session_summary,
  solver_links,
)
from session_analysis.unreviewed.transcript_layout import (
  AlignedParts,
  Alignment,
  Block,
  Cell,
  ColumnLabel,
  Emphasis,
  Emphasized,
  FullWidthRow,
  Heading,
  Line,
  Link,
  LinkList,
  Paragraph,
  Placeholder,
  Table,
  TableRow,
  as_plain_text,
  as_web_page,
)

# How a double or redouble is written. A bid is spelled from its own level and
# strain instead, and a pass is not written at all.
_CALL_SPELLINGS: Mapping[CallKind, str] = {
  CallKind.DOUBLE: 'DBL',
  CallKind.REDOUBLE: 'RDBL',
}

# The doubling a double or redouble in the auction leaves the contract at.
_PENALTY_BY_CALL: Mapping[CallKind, Penalty] = {
  CallKind.DOUBLE: Penalty.DOUBLED,
  CallKind.REDOUBLE: Penalty.REDOUBLED,
}

# A strain as the sheet writes one, every spelling a single character. The
# canonical notrump is `NT`, which the sheet shortens to `N` — the spelling
# `notation.STRAIN_BY_LETTER` reads back either way. Keeping it one character
# wide is what stops a written contract running its parts together illegibly:
# `3NS` separates into a level, a strain and a declarer where `3NTS` does not.
_STRAIN_LETTERS: Mapping[Strain, str] = {
  Strain.CLUBS: 'C',
  Strain.DIAMONDS: 'D',
  Strain.HEARTS: 'H',
  Strain.SPADES: 'S',
  Strain.NOTRUMP: 'N',
}

# The same, with each suit drawn as its symbol, for the table a reader scans
# down rather than reads along.
_STRAIN_SYMBOLS: Mapping[Strain, str] = {
  Strain.CLUBS: '♣',
  Strain.DIAMONDS: '♦',
  Strain.HEARTS: '♥',
  Strain.SPADES: '♠',
  Strain.NOTRUMP: 'N',
}

# How each suit's symbol is drawn. Notrump, a letter, is drawn as the text is.
_SUIT_EMPHASES: Mapping[Strain, Emphasis] = {
  Strain.CLUBS: Emphasis.BLACK_SUIT,
  Strain.DIAMONDS: Emphasis.RED_SUIT,
  Strain.HEARTS: Emphasis.RED_SUIT,
  Strain.SPADES: Emphasis.BLACK_SUIT,
}

# The mark a contract's doubling trails, as the sheet writes it — the same
# spelling models.md's own worked example uses (`6H*W-1`).
_PENALTY_MARKS: Mapping[Penalty, str] = {
  Penalty.NONE: '',
  Penalty.DOUBLED: '*',
  Penalty.REDOUBLED: '**',
}

# How `What we could have done` marks a contract's doubling, where each suit is
# drawn as its symbol.
_PENALTY_LETTERS: Mapping[Penalty, str] = {
  Penalty.NONE: '',
  Penalty.DOUBLED: 'X',
  Penalty.REDOUBLED: 'XX',
}

# How the header names each kind of capture a reader would open as a recap. The
# club's PBN is left out: it is a deal file for programs, where its HTML is the
# same game's page for people.
_RECAP_NAMES: Mapping[TravellerSource, str] = {
  TravellerSource.ACBL_CLUB: 'ACBL',
  TravellerSource.ACBL_TOURNAMENT: 'ACBL',
  TravellerSource.CLUB_HTML: 'club',
}

# Scores and percentages are printed to the hundredth, rounding a half up the
# way a reader rounding by hand would: 17 of 32 is 53.13%, not banker's 53.12%.
_HUNDREDTHS = Decimal('0.01')

# How wide the web page holds a board's auction, in em: wide enough for nine
# auctions in ten as Arial draws them, the widest of the page's fonts, with room
# left for the dots that lead across to the lead. A longer auction wraps.
_AUCTION_WIDTH = 16.75

# Where a board's line sets its matchpoints, counting its number as the first
# cell: `_board_cells` lays the line out.
_MATCHPOINTS_COLUMN = 3


def preferences_for(
  session: Session, settings: configuration.Configuration
) -> configuration.TranscriptPreferences:
  """The preferences of whichever partner this session was played with.

  The partner is recognized by the names the session's travellers print our pair
  under. The default preferences serve a partner with none of their own, and a
  session no traveller has reached, which names nobody.
  """
  # The player's own name is set aside, since a partner sharing the player's
  # surname would otherwise match it wherever a traveller prints surnames alone.
  partner_names = {
    name
    for board in session.boards
    if board.our_pair
    for name in board.our_pair.names
    if not reconciliation.names_player(name, player_name=settings.player_name)
  }
  for partner, preferences in settings.transcripts.partners.items():
    if any(
      reconciliation.names_player(name, player_name=partner)
      for name in partner_names
    ):
      return preferences
  return settings.transcripts.default


def transcript_of(
  session: Session,
  preferences: configuration.TranscriptPreferences,
  *,
  shows_call_annotations: bool = False,
) -> Sequence[Block]:
  """The whole of one session, as blocks `transcript_layout` lays out.

  Everything a transcript says is worked out from the session alone:
  reconciliation has already written the travellers' contribution onto each
  board, so rendering reads no other record.

  Args:
    session: the session to transcribe.
    preferences: which parts to include, and how to list the boards.
    shows_call_annotations: whether each call carries its announcement and alert
      mark, as `2D_H` or `3C!`, rather than standing bare as `2D` or `3C`.
  """
  played = [board for board in session.boards if _was_played(board)]
  header = _header(session, has_played_boards=bool(played))
  if not played:
    return (header, Paragraph(('This session recorded no boards.',)))

  comparisons = double_dummy_comparison.compare_boards(session)
  summary = session_summary.summarize(played, comparisons, session.seating)
  error_lines = _error_lines(summary) if preferences.shows_error_lines else ()
  summarized = [*error_lines, *_summary_blocks(summary)]
  return (
    header,
    # A heading over nothing would mislead, so a session with nothing to
    # summarize has none.
    *([Heading('Summary'), *summarized] if summarized else []),
    _board_table(
      played,
      comparisons,
      summary,
      session.seating,
      splits_boards_by_player=preferences.splits_boards_by_player,
      shows_call_annotations=shows_call_annotations,
    ),
    *(
      _could_have_blocks(played, summary, session.seating)
      if preferences.shows_could_have_table
      else ()
    ),
  )


def render_session(
  session: Session, preferences: configuration.TranscriptPreferences
) -> Iterator[str]:
  """The transcript of one session as plain text, a line at a time."""
  return as_plain_text(transcript_of(session, preferences))


def _header(session: Session, *, has_played_boards: bool) -> Paragraph:
  """The session's name and date, its recaps, and any caveat about it whole."""
  lines: list[Line] = [_session_title(session)]
  recaps = _recap_line(session.source)
  if recaps:
    lines.append(recaps)

  # A session no traveller has reached has no double-dummy analysis to compare
  # its results against — whether its game published no traveller, or
  # reconciliation has not yet run on it. The record cannot tell the two apart,
  # so the line states what they share rather than guessing. Left unsaid, an
  # absent column would read as a session whose every board came out even.
  if has_played_boards and not session.source.travellers:
    lines.append(
      'No traveller has reached this session; nothing to compare against.'
    )
  return Paragraph(tuple(lines))


def _recap_line(source: Source) -> Line | None:
  """A link to each recap published for the session, or None if none is.

  A recap is linked only where something fetched it, since a capture saved by
  hand carries no address (`CaptureReference`), and a guessed one would look no
  different from a real one.
  """
  links: list[Link] = []
  for capture in source.travellers:
    kind = traveller_store.capture_source(PurePosixPath(capture.path))
    name = _RECAP_NAMES.get(kind) if kind else None
    if capture.url and name:
      links.append(Link(name, capture.url))
  if not links:
    return None
  label = 'Recap: ' if len(links) == 1 else 'Recaps: '
  return (label, LinkList(tuple(links)))


def _session_title(session: Session) -> str:
  """The session's name and date, as one line."""
  # A date left unread is named rather than left blank, for the reason the `?…?`
  # marks exist: it should not read as a session that was never dated.
  date = session.date.isoformat() if session.date else 'date not read'
  return f'{session.event} — {date}'


def _was_played(board: Board) -> bool:
  """Whether the board's row records anything beyond its number.

  A form prints more rows than most sessions fill, and a sheet's last rows often
  carry a board number and nothing else: rows nobody reached. Such a board is
  stored like any other — nothing is garbage — but it was not played, and a line
  for it would read as one that was. A board played and otherwise left blank
  still has whatever matchpoints a traveller gave it.
  """
  return bool(
    board.auction
    or board.opening_lead
    or board.outcome
    or board.matchpoints is not None
  )


def _error_lines(summary: session_summary.SessionSummary) -> Iterator[Block]:
  """A line per player of ours for the reader to count their errors on.

  Left for the reader to fill in, since no record holds what a player judges
  their own errors to have been.
  """
  if summary.players:
    yield Paragraph(tuple(f'{player} error =' for player in summary.players))


def _summary_blocks(summary: session_summary.SessionSummary) -> Iterator[Block]:
  """The session's totals as a table, then its caveats.

  The table runs a section per role and then the net, a blank line between. A
  role's section opens on its total, and the rows below break that total down by
  which of us was in play, each indented a little and led by a dot. A session
  nothing could be scored or compared for gets no table at all — its header has
  already said why.

  Every row puts its numbers first and its words last, and labels its numbers in
  their cells rather than under a heading. A tab lines a column up only where
  all its values end between the same two tab stops, which numbers this short do
  in nearly any font and a heading such as `hands` does not. The indent leaves a
  percentage within its stop in a proportional font. A terminal's stops sit
  closer, and there an indented row's later columns slip one stop right.
  """
  whole = summary.whole_session
  if not whole.scored and not whole.compared:
    return

  columns = _SummaryColumns(
    has_matchpoints=bool(whole.scored), has_counts=bool(whole.compared)
  )
  sections: list[list[TableRow]] = []
  # A role we played no board in is left out entirely, rather than printing a
  # row of zeroes.
  if summary.declaring:
    total = summary.declaring_total
    sections.append(
      [
        columns.cells(total, f'We declared {_spell_hand_count(total.boards)}'),
        *(
          columns.breakdown_cells(totals, f'{player} played {totals.boards}')
          for player, totals in summary.declaring.items()
        ),
      ]
    )
  if summary.defending:
    total = summary.defending_total
    sections.append(
      [
        columns.cells(total, f'We defended {_spell_hand_count(total.boards)}'),
        *(
          columns.breakdown_cells(
            totals, f'{player} on lead for {totals.boards}'
          )
          for player, totals in summary.defending.items()
        ),
      ]
    )
  sections.append(
    [columns.cells(whole, f'Net, across {_spell_hand_count(whole.boards)}')]
  )

  # The blank row stays inside the one table, so that the columns still line up
  # on the web page from one section to the next.
  rows: list[TableRow] = []
  for index, section in enumerate(sections):
    if index:
      rows.append(FullWidthRow(''))
    rows.extend(section)
  yield Table(alignments=columns.alignments(), rows=tuple(rows))

  # In italics on the web page, as asides to the table, like the comments under
  # the boards.
  notes = tuple(
    (Emphasized(note, Emphasis.ASIDE),)
    for note in _summary_notes(summary, columns)
  )
  if notes:
    yield Paragraph(notes)


@dataclasses.dataclass(frozen=True)
class _SummaryColumns:
  """Which measures the summary prints, and each row's cells for them.

  A measure no board could supply is left out as a column, rather than printed
  empty all the way down: a teams game has no matchpoints at all, and a session
  whose traveller published no hands has no double-dummy counts.
  """

  has_matchpoints: bool
  # Both double-dummy counts, which are printed together or not at all.
  has_counts: bool

  def alignments(self) -> tuple[Alignment, ...]:
    """Every column left-aligned, so that an indented row shows its indent."""
    return (Alignment.LEFT,) * len(self.cells(session_summary.Totals(), ''))

  def cells(
    self, totals: session_summary.Totals, label: str
  ) -> tuple[str, ...]:
    """One row: each measure's total, then words saying what it covers."""
    matchpoints = (
      (_spell_percentage(totals.percentage),) if self.has_matchpoints else ()
    )
    counts = (
      (
        _spell_gain('DD', totals.whole_deal),
        _spell_gain('PLAY', totals.after_lead),
      )
      if self.has_counts
      else ()
    )
    return (*matchpoints, *counts, label)

  def breakdown_cells(
    self, totals: session_summary.Totals, label: str
  ) -> tuple[str, ...]:
    """A row breaking a total down: indented two spaces, its label led by a dot.

    The spaces sit inside the first cell, where the web page keeps them as well.
    """
    first, *rest = self.cells(totals, f'· {label}')
    return (f'  {first}', *rest)


def _summary_notes(
  summary: session_summary.SessionSummary, columns: _SummaryColumns
) -> Iterator[str]:
  """A line for each way the totals leave boards out, where any did.

  Worth saying, because a total over fewer hands than its label counts no longer
  matches the board lines printed below it.
  """
  whole = summary.whole_session
  unscored = whole.boards - whole.scored
  if columns.has_matchpoints and unscored:
    yield (
      f'({_spell_hand_count(unscored)} had no matchpoints, or no top to '
      f'score them against, and sat out of the percentages.)'
    )
  uncompared = whole.boards - whole.compared
  if columns.has_counts and uncompared:
    yield (
      f'({_spell_hand_count(uncompared)} had only one double-dummy count or '
      f'none, and sat out of DD and PLAY.)'
    )
  if summary.unplaced:
    yield (
      f'({_spell_hand_count(summary.unplaced)} had no seat of ours to go '
      f'under, and sat out of everything but the net.)'
    )


def _spell_hand_count(count: int) -> str:
  """A count of hands played, as `1 hand` or `3 hands`."""
  return f'{count} hand' if count == 1 else f'{count} hands'


def _spell_tops(tops: Sequence[Decimal]) -> str:
  """The tops boards were scored against: one, or the range they spanned."""
  if len(tops) == 1:
    return _plain_number(tops[0])
  return f'{_plain_number(tops[0])}-{_plain_number(tops[-1])}'


def _plain_number(value: Decimal) -> str:
  """A number without trailing zeroes or an exponent: `8`, not `8.0`."""
  return format(value.normalize(), 'f')


def _spell_percentage(percentage: Decimal | None) -> str:
  """A share of the top to the hundredth, as `46.09%`; empty if unscored."""
  if percentage is None:
    return ''
  return f'{percentage.quantize(_HUNDREDTHS, rounding=ROUND_HALF_UP)}%'


def _board_table(
  boards: Sequence[Board],
  comparisons: Mapping[int, double_dummy_comparison.BoardComparison],
  summary: session_summary.SessionSummary,
  seating: Seating | None,
  *,
  splits_boards_by_player: bool,
  shows_call_annotations: bool,
) -> Table:
  """The boards as one table, in sections by who of us declared or led.

  Without `splits_boards_by_player`, they run in one list instead, with no
  heading. Otherwise each section opens on a heading, such as `PL declaring`,
  and the sections follow the summary's groups in the summary's order, so a
  reader can look from a summary row to its boards. The top shares the first
  heading's line, set over the matchpoints. One table holds them all so that the
  columns line up from one section to the next.

  Each board's number links to the solver, where the board has a deal to open
  there, so in plain text a board's line can carry the link's address on a line
  under it. A board where our lead cost tricks carries a second comment line,
  naming the leads that would have cost none. On the web page the table allows
  notes between its rows, and holds the auctions, whose lengths vary most, to a
  set width.
  """
  sections = (
    _board_sections(boards, summary, seating)
    if splits_boards_by_player
    else [_BoardSection(heading=None, boards=tuple(boards))]
  )
  rows: list[TableRow] = []
  for index, section in enumerate(sections):
    # Bold and larger on the web page, so that the eye finds where each section
    # starts.
    heading = (
      Emphasized(section.heading, Emphasis.HEADING) if section.heading else ''
    )
    # A blank line sets each section off from the one before.
    if index:
      rows.append(FullWidthRow(''))
    # The top the boards were scored against opens the table, on the first
    # heading's line, over the column of matchpoints it scales: set well apart
    # from the summary above, so that it reads as the boards' context rather
    # than as the summary's last line. Italic, as context for reading the scores
    # rather than a score itself.
    if not index and summary.tops:
      top = Emphasized(f'TOP={_spell_tops(summary.tops)} mps', Emphasis.ASIDE)
      rows.append(
        ColumnLabel(
          _MATCHPOINTS_COLUMN, top, heading=heading, is_set_apart=True
        )
      )
    elif heading:
      rows.append(FullWidthRow(heading))
    rows.extend(
      _board_rows(
        section.boards,
        comparisons,
        shows_call_annotations=shows_call_annotations,
      )
    )
  return Table(
    alignments=(Alignment.LEFT,) * 6,
    rows=tuple(rows),
    allows_notes_between_rows=True,
    second_column_width=_AUCTION_WIDTH,
  )


@dataclasses.dataclass(frozen=True)
class _BoardSection:
  """A run of boards under one heading, or under none."""

  heading: str | None
  boards: tuple[Board, ...]


def _board_sections(
  boards: Sequence[Board],
  summary: session_summary.SessionSummary,
  seating: Seating | None,
) -> Sequence[_BoardSection]:
  """The boards split into the summary's groups, each keeping its boards' order.

  The boards we declared come first, then the ones we defended, each group in
  the summary's order of who. A board no group takes — passed out, say — comes
  last, under `Other hands`. A session that places no board at all has no groups
  to head, so its boards stand as one run with no heading.
  """
  grouped: dict[session_summary.Group | None, list[Board]] = {}
  for board in boards:
    group = session_summary.group_of(board, seating)
    grouped.setdefault(group, []).append(board)
  if set(grouped) == {None}:
    return [_BoardSection(heading=None, boards=tuple(boards))]

  sections: list[_BoardSection] = []
  for declared_by_us, players, role in (
    (True, summary.declaring, 'declaring'),
    (False, summary.defending, 'on lead'),
  ):
    for player in players:
      group = session_summary.Group(
        declared_by_us=declared_by_us, player=player
      )
      sections.append(
        _BoardSection(heading=f'{player} {role}', boards=tuple(grouped[group]))
      )
  if None in grouped:
    sections.append(
      _BoardSection(heading='Other hands', boards=tuple(grouped[None]))
    )
  return sections


def _board_rows(
  boards: Sequence[Board],
  comparisons: Mapping[int, double_dummy_comparison.BoardComparison],
  *,
  shows_call_annotations: bool,
) -> Sequence[TableRow]:
  """A run of boards, a line apiece, some with a comment line under it."""
  rows: list[TableRow] = []
  follows_comment = False
  for board in boards:
    # A blank line closes off the comments of the board before, so they read as
    # that board's rather than as the start of this one's. It goes here rather
    # than after the comment so that a run never ends on one.
    if follows_comment:
      rows.append(FullWidthRow(''))

    # A board whose number went unread reaches no traveller row, and so has no
    # comparison waiting for it under any key.
    schedule = board.number.schedule
    compared = comparisons.get(schedule.number) if schedule else None
    rows.append(
      _board_cells(
        board, compared, shows_call_annotations=shows_call_annotations
      )
    )
    safe_leads = compared.safe_leads if compared else None
    if safe_leads:
      # Italic on the web page, setting the comment apart from the board lines
      # around it.
      comment = Emphasized(_spell_safe_leads(safe_leads), Emphasis.ASIDE)
      rows.append(FullWidthRow(comment))
    follows_comment = bool(safe_leads)
  return rows


def _board_cells(
  board: Board,
  compared: double_dummy_comparison.BoardComparison | None,
  *,
  shows_call_annotations: bool,
) -> tuple[Cell, ...]:
  """One board's line, a cell empty where nothing was recorded or compared.

  The web page draws the contract and result bold, as what a reader scans the
  lines for, follows the matchpoints with their share of the top, and colors
  each count by the way it went.
  """
  number = _spell_number(board.number, prefix='#')
  solver_link = solver_links.solver_link(board)
  whole_deal = compared.whole_deal if compared else None
  after_lead = compared.after_lead if compared else None
  return (
    Link(number, solver_link) if solver_link else number,
    _spell_bidding(board, shows_call_annotations=shows_call_annotations),
    _spell_lead(board.opening_lead),
    _matchpoints_cell(board),
    _gain_cell('DD', whole_deal),
    _gain_cell('PLAY', after_lead),
  )


def _matchpoints_cell(board: Board) -> Cell:
  """Our matchpoints on the board as a count, then their share of the top.

  A count, `6 mps`, reads as a score at a glance, where a label leading the
  number does not register on a skim. The share reads the same whatever the top,
  where the matchpoints alone mean little without it. It follows in parentheses,
  muted on the web page, as `6 mps (67%)`.

  Empty until a traveller supplies the matchpoints, and without a share where
  none supplied the top.
  """
  if board.matchpoints is None:
    return ''
  # One matchpoint is singular, as a reader would say it. The space keeps the
  # count and its unit on one line of the web page.
  unit = 'mp' if board.matchpoints == 1 else 'mps'
  score = f'{_spell_matchpoints(board.matchpoints)}\N{NO-BREAK SPACE}{unit}'
  if not board.matchpoint_top:
    return score
  # From each float's shortest spelling, as `_spell_score` does, and rounded
  # half up to a whole percent, as a reader rounding by hand would.
  share = (
    Decimal(str(board.matchpoints)) * 100 / Decimal(str(board.matchpoint_top))
  )
  percent = share.quantize(Decimal(1), rounding=ROUND_HALF_UP)
  return (
    f'{score}\N{NO-BREAK SPACE}',
    Emphasized(f'({percent}%)', Emphasis.MUTED),
  )


def _gain_cell(label: str, tricks_gained: int | None) -> Cell:
  """What our side gained on one of the counts, as a cell of a board's line.

  On the web page a gain is drawn blue and a loss red, label and value alike, so
  that the eye finds the boards that went either way. A board that came out even
  stays plain.
  """
  spelled = _spell_gain(label, tricks_gained)
  # Neither an even board nor one left uncompared went either way.
  if not tricks_gained:
    return spelled
  direction = Emphasis.GOOD if tricks_gained > 0 else Emphasis.BAD
  return Emphasized(spelled, direction)


def _could_have_blocks(
  boards: Sequence[Board],
  summary: session_summary.SessionSummary,
  seating: Seating | None,
) -> Iterator[Block]:
  """The table for working out what the session could have scored.

  `Can Do` starts out as the score each board actually got, and `Action` empty,
  for the reader to revise. A session with no matchpoints has nothing to revise,
  and gets no table.
  """
  if not summary.whole_session.scored:
    return

  yield Heading('What we could have done')
  # Where the revised score would have placed, for the reader to fill in from
  # the club's standings.
  standing = (
    Placeholder('place overall'),
    ' and ',
    Placeholder('place in strat'),
    ' earning ',
    Placeholder('points'),
    ' masterpoints',
  )
  yield Paragraph((standing,))

  # In a proportional font these headings overrun a tab stop, so in plain text
  # the header row drifts right of the columns beneath it. That is accepted: the
  # body rows still line up, and the web page's table is exact.
  rows: list[TableRow] = [('Board', '', 'By', 'Actual', 'Can Do', 'Action')]
  for board in boards:
    score = _spell_score(board.matchpoints)
    rows.append(
      (
        _spell_number(board.number),
        _contract_cell(board.outcome),
        _spell_declarer(board, seating),
        score,
        score,
        '',
      )
    )
  average = _spell_percentage(summary.whole_session.percentage)
  # Labelled in the contract's column, which is as wide as the label, so that in
  # plain text the averages reach the same tab stop as the scores above.
  rows.append(('', 'AVERAGE', '', average, average, ''))
  yield Table(
    alignments=(
      Alignment.RIGHT,
      Alignment.LEFT,
      Alignment.LEFT,
      Alignment.RIGHT,
      Alignment.RIGHT,
      Alignment.RIGHT,
    ),
    rows=tuple(rows),
    is_monospaced=True,
  )


def _contract_cell(outcome: Outcome | None) -> Cell:
  """A contract and its result as one value, its parts lined up down the column.

  Suits are drawn as symbols and a doubling as `X` or `XX`, so four spades
  doubled, made by East, is `4♠XE+4`. A board with no contract to split is
  written as its line writes it: `PASSED OUT`, say.

  The doubling shares a part with the bid, so that it sits right against the bid
  in every row.
  """
  resolution = outcome.resolution if outcome else None
  if not isinstance(resolution, PlayedContract):
    return _spell_outcome(outcome)
  contract = resolution.contract
  symbol = _STRAIN_SYMBOLS[contract.strain]
  emphasis = _SUIT_EMPHASES.get(contract.strain)
  return AlignedParts(
    (
      (
        str(contract.level),
        Emphasized(symbol, emphasis) if emphasis else symbol,
        _PENALTY_LETTERS[contract.penalty],
      ),
      contract.declarer.value,
      _spell_result(contract.level, resolution.result.tricks_taken),
    )
  )


def _spell_declarer(board: Board, seating: Seating | None) -> str:
  """Who declared: one of us by our short name, or `(opp)` for an opponent.

  For example, `FL` for a board First Last declared, or the seat, `E`, where no
  seating says who sat there. An opponent goes unnamed because no source says
  which of their pair sat where. Empty for a board `session_summary.group_of`
  cannot place, such as one passed out.
  """
  group = session_summary.group_of(board, seating)
  if not group:
    return ''
  return group.player if group.declared_by_us else '(opp)'


def _spell_number(number: BoardNumber, *, prefix: str = '') -> str:
  """The board number, or its transcription where it went unread."""
  if not number.schedule:
    return _unreadable(number.raw)
  return f'{prefix}{number.schedule.number}'


def _spell_bidding(board: Board, *, shows_call_annotations: bool) -> Cell:
  """The auction run on into the contract cell, as one cell of the line.

  Where the auction visibly ends in the contract, the cell adds only what the
  final bid leaves out, joined onto it: `4S (5C)` and `5CN+5` read `4S (5C)N+5`.
  Anywhere else — a passed-out board, an auction left unfinished, a contract
  cell disagreeing with the auction — the two are written out in full, side by
  side, so that nothing but a pass goes unseen. A final bid shown with its
  annotation is written out apart from the contract too: run together, `1N_F`
  and `1NW+1` would read `1N_FW+1`, the declarer lost in the announcement.

  Either way, the web page draws the contract and its result bold: the final bid
  with what the cell adds to it, or the contract cell written out.
  """
  resolution = board.outcome.resolution if board.outcome else None
  if isinstance(resolution, PlayedContract):
    final_bid = _final_bid_position(board.auction, resolution.contract)
    if final_bid is not None and not (
      shows_call_annotations and _is_annotated(board.auction[final_bid])
    ):
      calls = _spell_auction(
        board.auction[:final_bid],
        shows_call_annotations=shows_call_annotations,
      )
      final_call = _spell_entry(
        board.auction[final_bid],
        shows_call_annotations=shows_call_annotations,
      )
      return _bidding_cell(calls, final_call + _contract_suffix(resolution))

  return _bidding_cell(
    _spell_auction(
      board.auction, shows_call_annotations=shows_call_annotations
    ),
    _spell_outcome(board.outcome),
  )


def _bidding_cell(calls: str, contract: str) -> Cell:
  """Calls and then a contract as one cell, a space apart.

  On the web page the contract is bold, so that the eye finds it and its result
  first. Either may be empty, and then the cell holds the other alone.
  """
  if not contract:
    return calls
  bold = Emphasized(contract, Emphasis.STRONG)
  if not calls:
    return bold
  return (f'{calls} ', bold)


def _final_bid_position(
  auction: Sequence[AuctionEntry], contract: Contract
) -> int | None:
  """Where the auction bids the contract, if it visibly ends there.

  Only passes, doubles and redoubles may follow that bid. A double the auction
  shows must be the one the contract cell records: one the auction leaves out is
  merely unwritten, but one contradicting the cell is a disagreement worth
  seeing. An unread call could be anything, the final bid included, so it stops
  the search too.
  """
  stated: Penalty | None = None
  for position in reversed(range(len(auction))):
    call = auction[position].call
    if not call:
      return None
    if call.kind == CallKind.BID:
      if (call.level, call.strain) != (contract.level, contract.strain):
        return None
      if stated and stated != contract.penalty:
        return None
      return position
    # Walking back, the first double or redouble met is the one that stands.
    if not stated:
      stated = _PENALTY_BY_CALL.get(call.kind)
  return None


def _spell_auction(
  entries: Sequence[AuctionEntry], *, shows_call_annotations: bool
) -> str:
  """The auction as one space-separated run of calls, its passes left out."""
  # An unread call stays in, since it might not have been a pass. An annotated
  # pass stays out, like every other: the line omits passes by one rule.
  written_entries = (
    entry
    for entry in entries
    if not entry.call or entry.call.kind != CallKind.PASS
  )
  return ' '.join(
    _spell_entry(entry, shows_call_annotations=shows_call_annotations)
    for entry in written_entries
  )


def _spell_entry(entry: AuctionEntry, *, shows_call_annotations: bool) -> str:
  """One written call, in parentheses when it was the opponents'.

  With `shows_call_annotations`, an understood call carries its annotation after
  it, as in `(2D_H)` or `3C!`.
  """
  call = _spell_call(entry.call) if entry.call else None
  if call and shows_call_annotations:
    call += _spell_annotation(entry)
  # An unparsed token has no parse to spell from, so its raw transcription
  # stands as written, alert mark and announcement included.
  spelled = call or _unreadable(entry.raw)
  return _circled(spelled, entry.by_opponents)


def _is_annotated(entry: AuctionEntry) -> bool:
  """Whether a call carries an alert mark or an announcement."""
  return entry.alerted or bool(entry.call and entry.call.announcement)


def _spell_annotation(entry: AuctionEntry) -> str:
  """A call's announcement and then its alert mark, in the sheet's own marks.

  The order is the one the parser reads back, so `2D_H!` and never `2D!_H`.
  Empty where the sheet wrote neither.
  """
  announcement = entry.call.announcement if entry.call else None
  spelled = _spell_announcement(announcement) if announcement else ''
  return spelled + ('!' if entry.alerted else '')


def _spell_announcement(announcement: Announcement) -> str:
  """An announcement in the sheet's marks, spelled from its parse.

  `_H` shows hearts, as a transfer does; `_5` promises five cards in the bid's
  own suit; `_F` and `_SF` are forcing and semi-forcing; and `^5_7` is a notrump
  range of 15-17, each bound written as its ones digit, with a `+` on a soft
  floor. Spelling from the parse means one spelling reaches the reader, however
  the sheet happened to write it: `_s` and `_2^0` come back as `_S` and `^0_2`.
  """
  kind = announcement.type
  if kind == AnnouncementType.ARTIFICIAL_SUIT and announcement.shown_strain:
    return f'_{_STRAIN_LETTERS[announcement.shown_strain]}'
  if kind == AnnouncementType.MIN_SUIT_LENGTH and announcement.minimum_length:
    return f'_{announcement.minimum_length}'
  if kind == AnnouncementType.FORCING:
    return '_F'
  if kind == AnnouncementType.SEMI_FORCING:
    return '_SF'
  minimum = announcement.minimum_points
  maximum = announcement.maximum_points
  if kind == AnnouncementType.NT_RANGE and minimum and maximum:
    # The sheet implies the tens digit of each bound, which is always `1`.
    soft = '+' if announcement.minimum_points_is_soft else ''
    return f'^{minimum % 10}{soft}_{maximum % 10}'

  # A form the parser did not recognize has no parse to spell from, so its
  # transcription stands. The parser keeps the markers on a superscript form but
  # drops the `_` from a lone subscript, so that one is restored here.
  raw = announcement.raw
  return raw if '^' in raw else f'_{raw}'


def _circled(call: str, by_opponents: bool) -> str:
  """A call in parentheses when the sheet circled it as the opponents'."""
  return f'({call})' if by_opponents else call


def _spell_call(call: Call) -> str | None:
  """An understood call as the sheet writes it, or None if it cannot be spelled.

  A bid holds its level and strain and every other kind of call holds neither,
  so a bid missing either is a shape the parser does not produce. Returning None
  rather than spelling a partial bid sends such a call down the same path as one
  that never parsed, where the raw transcription makes the trouble visible
  instead of a plausible-looking bid hiding it.
  """
  if call.kind != CallKind.BID:
    return _CALL_SPELLINGS[call.kind]
  if not call.level or not call.strain:
    return None
  return f'{call.level}{_STRAIN_LETTERS[call.strain]}'


def _spell_outcome(outcome: Outcome | None) -> str:
  """The contract cell: the contract and its result, run together as written."""
  if not outcome:
    return ''
  resolution = outcome.resolution
  if not resolution:
    return _unreadable(outcome.raw)
  if isinstance(resolution, Passout):
    # The sheet strikes such a cell through, which has no rendering here that a
    # reader would not take for an empty column, so it is spelled out.
    return 'PASSED OUT'

  contract = resolution.contract
  strain = _STRAIN_LETTERS[contract.strain]
  return f'{contract.level}{strain}{_contract_suffix(resolution)}'


def _contract_suffix(played: PlayedContract) -> str:
  """What a contract cell says beyond its bid: doubling, declarer and result."""
  contract = played.contract
  return (
    f'{_PENALTY_MARKS[contract.penalty]}{contract.declarer}'
    f'{_spell_result(contract.level, played.result.tricks_taken)}'
  )


def _spell_result(level: int, tricks_taken: int) -> str:
  """A result in the sheet's convention: tricks beyond book, or tricks short.

  The two halves count from different places, which is the convention spec.md
  `#notation` records: a contract that came home is written `+N` for the tricks
  it took above book, so `4C` making exactly is `+4` rather than `=`, while one
  that failed is written with a minus sign and N, the tricks it fell short by.
  The sign is a true minus sign, as `spec.md` writes it, rather than a hyphen.
  """
  tricks_needed = level + notation.BOOK
  if tricks_taken >= tricks_needed:
    return f'+{tricks_taken - notation.BOOK}'
  return f'\N{MINUS SIGN}{tricks_needed - tricks_taken}'


def _spell_lead(lead: Lead | None) -> str:
  """The opening lead, labelled so it cannot be misread as a bid.

  The label is what separates `9oH` from a call: both are a digit and a letter,
  and the `o` for the spoken 'of' is the only thing between them. A space sets
  the label off from the card, which `=` would run into, and keeps the two on
  one line of the web page.

  A lead the sheet recorded as not played — a cell struck through rather than
  illegible — carries no issue and no card, and shows as written.
  """
  if not lead:
    return ''
  if lead.card:
    card = lead_spelling.spell_card(lead.card)
  elif lead.issues:
    card = _unreadable(lead.raw)
  else:
    card = lead.raw.strip()
  return f'lead\N{NO-BREAK SPACE}{card}'


def _spell_safe_leads(safe_leads: double_dummy_comparison.SafeLeads) -> str:
  """The leads that would have cost nothing, as a comment line under a board.

  For example, `- DD lead: any spade`. The dash marks it as a comment, as it
  does the solver link's address in plain text, and `DD` says whose judgment of
  safe it is: the double dummy's, which sees all four hands.
  """
  return f'- DD lead: {lead_spelling.spell_safe_leads(safe_leads)}'


def _spell_matchpoints(matchpoints: float | None) -> str:
  """Our matchpoints on the board, empty until a traveller supplies them."""
  # A bottom board scores zero, so absence has to be tested for rather than
  # falsiness. `g` drops the trailing `.0` a whole score would otherwise carry
  # while leaving a half score its `.5`.
  if matchpoints is None:
    return ''
  return f'{matchpoints:g}'


def _spell_score(matchpoints: float | None) -> str:
  """Our matchpoints on the board to the hundredth, as `7.50`, or empty."""
  if matchpoints is None:
    return ''
  # The float's shortest spelling is the value its source printed, so it rounds
  # as printed rather than as the nearest binary fraction.
  exact = Decimal(str(matchpoints))
  return str(exact.quantize(_HUNDREDTHS, rounding=ROUND_HALF_UP))


def _spell_gain(label: str, tricks_gained: int | None) -> str:
  """What our side gained on one of the counts, as a signed trick count.

  Every value carries its sign, `+0` included, so that a column reads as a
  comparison rather than as a stray count of tricks. A loss's sign is a minus
  sign rather than a hyphen, as wide as a gain's plus. Empty where no comparison
  could be made — `double_dummy_comparison` says what leaves one unmade.
  """
  # A board that came out exactly even gained zero, so a column is filled on a
  # stated value rather than on a truthy one.
  if tricks_gained is None:
    return ''
  sign = '\N{MINUS SIGN}' if tricks_gained < 0 else '+'
  return f'{label}{sign}{abs(tricks_gained)}'


def _unreadable(raw: str) -> str:
  """A transcription no parse could understand, marked as standing unread."""
  return f'?{raw.strip()}?'


def _write_page(path: Path, page: str) -> None:
  """Write a web page to `path`, creating its directory if need be."""
  path.parent.mkdir(parents=True, exist_ok=True)
  path.write_text(page, encoding='utf-8')


def main(
  argv: Sequence[str] | None = None,
  *,
  find_private_tree: Callable[[], PrivateTree] = discover_private_tree,
  load_configuration: Callable[
    [PrivateTree], configuration.Configuration
  ] = configuration.load_configuration,
  write_page: Callable[[Path, str], None] = _write_page,
) -> int:
  """Transcribe each session record named, or every stored one.

  Prints the transcripts as plain text, or with `--page` writes each as a web
  page instead, beside its plain text in the private tree's `transcripts`.

  Args:
    argv: the command line, without the program's name; `sys.argv`'s when None.
    find_private_tree: locates the private tree, which holds the configuration,
      the stored records and the transcripts; injectable so tests never touch
      the real one.
    load_configuration: reads the configuration in that tree, which says what
      each partner's transcripts hold; injectable so tests need no file.
    write_page: writes a page to a path; injectable so tests need no disk.

  Returns:
    The exit status: non-zero if the configuration or any record could not be
    read, or any page written, so a run that skipped one is distinguishable
    from one that did everything asked of it.
  """
  arguments = _parse_args(argv)
  tree = _private_tree(find_private_tree)
  if not tree:
    return 1
  try:
    settings = load_configuration(tree)
  except configuration.ConfigurationError as error:
    print(error, file=sys.stderr)
    return 1

  records: Sequence[Path] = arguments.records
  if not records:
    records = _stored_records(tree)
    if not records:
      print('No sessions have been digitized yet.', file=sys.stderr)
      return 1

  sessions = [
    session for record in records if (session := _read_session(record))
  ]
  status = 0 if len(sessions) == len(records) else 1
  shows_call_annotations: bool = arguments.call_annotations
  if not arguments.page:
    # Built lazily, so that each session prints as soon as it is transcribed,
    # rather than all of them at the end.
    _print_transcripts(
      transcript_of(
        session,
        preferences_for(session, settings),
        shows_call_annotations=shows_call_annotations,
      )
      for session in sessions
    )
    return status

  for session in sessions:
    path = tree.transcripts / f'{session.session_key}.html'
    transcript = transcript_of(
      session,
      preferences_for(session, settings),
      shows_call_annotations=shows_call_annotations,
    )
    page = as_web_page(_session_title(session), [transcript])
    try:
      write_page(path, page)
    except OSError as error:
      print(f'could not write {path}: {error}', file=sys.stderr)
      status = 1
    else:
      # Named on standard error, so the page can be found and opened by hand.
      print(f'wrote {path}', file=sys.stderr)
  return status


def _private_tree(
  find_private_tree: Callable[[], PrivateTree],
) -> PrivateTree | None:
  """The private tree, or None with a complaint on standard error."""
  try:
    return find_private_tree()
  except (FileNotFoundError, RuntimeError) as error:
    print(f'could not find the private tree: {error}', file=sys.stderr)
    return None


def _print_transcripts(transcripts: Iterable[Sequence[Block]]) -> None:
  """Print each transcript as plain text, a blank line between two."""
  for index, transcript in enumerate(transcripts):
    if index:
      print()
    for line in as_plain_text(transcript):
      print(line)


def _read_session(record: Path) -> Session | None:
  """The session a record holds, or None with a complaint on standard error.

  A record that cannot be read costs its own transcript and not the run's:
  pointed at a whole tree, the command should still print the records it can.
  """
  try:
    text = record.read_text()
  except OSError as error:
    print(f'could not read {record}: {error}', file=sys.stderr)
    return None

  try:
    return Session.model_validate_json(text)
  except ValueError as error:
    print(f'{record} holds no session record: {error}', file=sys.stderr)
    return None


def _stored_records(tree: PrivateTree) -> Sequence[Path]:
  """Every stored session record, the reviewed and the pending alike.

  The pending records sit inside the session root, so one walk finds both — a
  session reads back the same whether or not review has reached it yet.
  """
  root = tree.session_records
  if not root.is_dir():
    return ()
  return sorted(root.rglob('*.json'))


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
  """Parse the command line: which session records to transcribe, and how."""
  parser = argparse.ArgumentParser(
    description='Transcribe a digitized session: a summary, a line per board '
    'in the shorthand the scoresheet itself was written in, and a table for '
    'working out what the session could have scored.'
  )
  parser.add_argument(
    'records',
    nargs='*',
    type=Path,
    help='the session records to transcribe; every stored session by default',
  )
  parser.add_argument(
    '--page',
    action='store_true',
    help='write each transcript as a web page beside its plain text, in the '
    "private tree's transcripts/, instead of printing it; a page's tables keep "
    'their columns lined up when pasted into an email',
  )
  parser.add_argument(
    '--call-annotations',
    action='store_true',
    help="write each call's announcement and alert mark onto it in the "
    "sheet's own marks, as in 1N_F, 2D_H or 3C!",
  )
  return parser.parse_args(argv)


if __name__ == '__main__':
  sys.exit(main())
