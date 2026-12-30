# Copyright 2026 Ilya Sherman (ishermandom@)
# SPDX-License-Identifier: MIT
"""Laying a transcript out as a web page, for pasting into an email.

A transcript is built as a short run of blocks, and `as_web_page` lays them out.
Its tables are real tables, each column aligned the way its values read best.
The exception is a table whose rows a reader writes notes between, which the
page sets as lines of text instead.
"""

import dataclasses
import enum
import html
import math
from collections.abc import Mapping, Sequence


class Alignment(enum.StrEnum):
  """Where a table column's values sit within it."""

  LEFT = 'left'
  CENTER = 'center'
  RIGHT = 'right'


@dataclasses.dataclass(frozen=True)
class Placeholder:
  """Text for the reader to replace, written in square brackets.

  It is drawn in red, the color a reader fills it in with, so that typing over
  it keeps the color.
  """

  text: str


@dataclasses.dataclass(frozen=True)
class Link:
  """Text that is itself a link to a web address."""

  text: str
  url: str


@dataclasses.dataclass(frozen=True)
class LinkList:
  """Links named one after another, a comma between two.

  For example, the places a session is published: `ACBL, club`.
  """

  links: tuple[Link, ...]


class Emphasis(enum.Enum):
  """How a run of text stands apart from the rest of its line."""

  # Gray, for what a reader passes over on the way to what they scan for.
  MUTED = enum.auto()
  # Bold, for what a reader scans the line for.
  STRONG = enum.auto()
  # Blue, for news that is good for the reader.
  GOOD = enum.auto()
  # Red, for news that is bad for the reader.
  BAD = enum.auto()
  # Italic, for a remark about the line above rather than a line of its own, or
  # for the name over a column.
  ASIDE = enum.auto()
  # Bold, larger, in slate small capitals, and set a little apart from the line
  # above, for a heading that opens a run of lines.
  HEADING = enum.auto()
  # For a suit symbol. Hearts and diamonds are red, as on a card; spades and
  # clubs keep the color of the text, black on a page left white. A diamond is
  # set a little larger than the rest, since its narrow shape looks small beside
  # them at the same height.
  BLACK_SUIT = enum.auto()
  HEART = enum.auto()
  DIAMOND = enum.auto()


@dataclasses.dataclass(frozen=True)
class Emphasized:
  """Text set in an emphasis of its own."""

  text: str
  emphasis: Emphasis


# One piece of a line.
Piece = str | Placeholder | Link | LinkList | Emphasized

# A line of text, whole or in pieces, some of them placeholders or links.
Line = str | tuple[Piece, ...]


@dataclasses.dataclass(frozen=True)
class Paragraph:
  """Lines that belong together, set with no blank line between them."""

  lines: tuple[Line, ...]


@dataclasses.dataclass(frozen=True)
class FullWidthRow:
  """A table row holding one value across every column.

  For example, `FullWidthRow('')` is a blank line, and
  `FullWidthRow(Emphasized('- a comment', Emphasis.ASIDE))` an italic comment on
  the row above.
  """

  content: str | Emphasized


@dataclasses.dataclass(frozen=True)
class ColumnLabel:
  """A table row labeling one column, its text set over that column's values.

  For example, `ColumnLabel(3, Emphasized('TOP=5 mps', Emphasis.ASIDE))` sets an
  italic `TOP=5 mps` over the fourth column, the row's other cells empty. A
  table allowing notes lines it up with the column's values, past the separator
  they open with, and leaves the rest of its line empty — a held column without
  the dots a value would lead across from.

  A heading for the rows below can open the label's line, as `PL declaring`
  does. A real table writes it in the first cell. A table allowing notes runs it
  across the empty columns before the label without widening any of them, so
  that the label still lands over its column, and sets the label's text on the
  heading's baseline, though the heading may be set larger.
  """

  # The column's place, counting the first as 0.
  column: int
  content: str | Emphasized
  # Text opening the label's line, or '' for none. It needs a label past the
  # first column, the column it fills.
  heading: str | Emphasized = ''
  # Whether a gap is set above the label, so that it reads with the rows below
  # it rather than with whatever comes before.
  is_set_apart: bool = False

  def __post_init__(self) -> None:
    """Rejects a heading for a label that would land on top of it."""
    if self.heading and not self.column:
      raise ValueError(
        f'A heading needs a label past the first column; got {self!r}'
      )


# One piece of a table cell.
CellPiece = str | Link | Emphasized

# One value in a table: one piece, or a run of pieces read as one value.
CellValue = CellPiece | tuple[CellPiece, ...]


@dataclasses.dataclass(frozen=True)
class AlignedParts:
  """A cell's value in parts, each lined up with the same part of other rows.

  For example, `AlignedParts(('5♠X', 'E', '+5'))` above `AlignedParts(('3N',
  'S', '+4'))` sets the declarers one under the other, and the results likewise,
  with a small gap between neighboring parts. The parts stay one value in one
  cell, so they copy as `5♠XE+5` and `3NS+4`.

  Every such cell in a column has the same number of parts, and its table is a
  monospaced one, whose equal letters make a part's width easy to foresee.
  """

  parts: tuple[CellValue, ...]


# What one cell of a table holds: a value, or one whose parts line up from row
# to row.
Cell = CellValue | AlignedParts

# A row of cells, one per column, one value spanning them all, or a label over
# one column.
TableRow = tuple[Cell, ...] | FullWidthRow | ColumnLabel


@dataclasses.dataclass(frozen=True)
class Table:
  """Rows whose cells line up in columns."""

  # One per column.
  alignments: tuple[Alignment, ...]
  rows: tuple[TableRow, ...]
  # Whether a reader should be able to write notes between its rows. Most email
  # editors can type into a row of a pasted table but cannot add one, so the
  # page sets such a table's rows as lines of text instead, each cell held to
  # its column's width.
  allows_notes_between_rows: bool = False
  # For a table allowing notes, a width in em to hold its second column to,
  # rather than setting the column as wide as its widest value. Sizing a column
  # to its widest suits values of much the same length, but values as varied as
  # auctions would leave most lines a wide gap. Held to a width that fits most
  # of them instead, a longer value wraps within the column, and dots lead the
  # eye across from a shorter one to the next.
  second_column_width: float | None = None
  # Whether the table is set in a monospaced font, so that its letters and
  # digits line up from row to row. It has no effect on a table allowing notes.
  is_monospaced: bool = False
  # Whether a thin line runs under the first row and another over the last,
  # setting apart column names and averages, say. A ruled table's rows are also
  # spaced a little. It has no effect on a table allowing notes.
  is_ruled: bool = False

  def __post_init__(self) -> None:
    """Rejects cells in aligned parts where the parts would not line up."""
    has_aligned_parts = any(
      isinstance(cell, AlignedParts)
      for row in self.rows
      if isinstance(row, tuple)
      for cell in row
    )
    lines_up_parts = self.is_monospaced and not self.allows_notes_between_rows
    if has_aligned_parts and not lines_up_parts:
      raise ValueError(
        'AlignedParts need a monospaced table that allows no notes between its '
        f'rows; got {self!r}'
      )


@dataclasses.dataclass(frozen=True)
class Heading:
  """A heading opening a part of the page, such as `Summary`.

  It is set as `Emphasis.HEADING` sets a run of text, a little closer to what it
  heads than to what comes before.
  """

  text: str


# What a transcript is built from: headings, runs of lines, and tables.
Block = Heading | Paragraph | Table


def _cells_of(
  row: tuple[Cell, ...] | ColumnLabel,
  column_count: int,
  *,
  includes_heading: bool = True,
) -> tuple[Cell, ...]:
  """A row's cells, a column label's spelled out with the others empty.

  A label's heading fills the first cell, unless `includes_heading` is false.
  """
  if not isinstance(row, ColumnLabel):
    return row
  cells: list[Cell] = [''] * column_count
  if includes_heading:
    cells[0] = row.heading
  cells[row.column] = row.content
  return tuple(cells)


def _cell_pieces(cell: Cell) -> tuple[CellPiece, ...]:
  """A cell's pieces, whether it holds one or a run of them."""
  if isinstance(cell, AlignedParts):
    return tuple(piece for part in cell.parts for piece in _cell_pieces(part))
  return cell if isinstance(cell, tuple) else (cell,)


def _cell_text(cell: Cell) -> str:
  """The text of a cell, its links and emphasis left off."""
  return ''.join(_text_of(piece) for piece in _cell_pieces(cell))


def _text_of(piece: CellPiece) -> str:
  """The text of one piece of a cell."""
  return piece if isinstance(piece, str) else piece.text


def as_web_page(title: str, documents: Sequence[Sequence[Block]]) -> str:
  """A web page laying out each document in turn, a rule between them.

  Every style an email needs sits on the page's paragraphs and cells, so that it
  stays attached to whatever part of the page is copied into the email. The
  page's style sheet holds only styles for reading the page in a browser.
  """
  sections = '\n<hr>\n'.join(
    '\n'.join(_block_html(block) for block in document)
    for document in documents
  )
  return (
    '<!doctype html>\n'
    '<html lang="en">\n'
    '<head>\n'
    '<meta charset="utf-8">\n'
    f'<title>{html.escape(title)}</title>\n'
    f'<style>body {{ margin: 2em; }} {_PAGE_SUIT_RULES}</style>\n'
    '</head>\n'
    '<body>\n'
    f'{sections}\n'
    '</body>\n'
    '</html>\n'
  )


# The page's typeface, set on every paragraph and cell so that it travels with a
# copy pasted into an email. A message can name only fonts its reader already
# has, since most mail clients, Gmail among them, load none from the web. So the
# list runs from Calibri, the typeface the emails are usually written in,
# through fonts most readers have:
#
# - `Calibri` comes with Windows and with Microsoft Office.
# - `Carlito` is drawn to Calibri's measurements, and comes with ChromeOS and
#   many Linux systems.
# - `Arial` and `Helvetica` cover Windows and Apple systems without Office.
# - `sans-serif` ends the list on the reader's own sans-serif, such as Roboto on
#   Android, rather than on their default, which is often a serif.
_FONT = 'font-family: Calibri, Carlito, Arial, Helvetica, sans-serif'

# The typeface of a monospaced table: Consolas on Windows, drawn as a companion
# to Calibri, and Menlo on a Mac. It states no size, so the table takes the
# email's own.
_MONOSPACED_FONT = "font-family: Consolas, Menlo, 'Courier New', monospace"

# Set on every paragraph.
_PARAGRAPH_STYLE = f'margin: 0 0 1em; {_FONT}'

# Set on every heading's paragraph: a little space above, and less below, so
# that a heading sits with what it heads.
_HEADING_PARAGRAPH_STYLE = f'margin: 0.6em 0 0.3em; {_FONT}'

# Set on every cell, along with its table's font. The padding keeps a gap of a
# word or so between columns, wide enough that two columns of numbers never read
# as one. `nowrap` stops an auction wrapping inside its cell.
#
# `nowrap` also folds any line break written into a cell's markup into a single
# space, where `pre` would show it. Some mail programs re-wrap the markup of a
# message they quote in a reply, Windows Live Mail among them, and so break
# lines inside cells. `_cell_html` keeps a row's indent under `nowrap`.
#
# Cells align by their baselines, so that a row reads straight across even where
# a mail program draws one of its symbols taller than the text.
_CELL_STYLE = 'white-space: nowrap; vertical-align: baseline'

# The room around a cell's value. A ruled table's rows are spaced apart as well.
_CELL_PADDING = 'padding: 0 1.5em 0 0'
_RULED_CELL_PADDING = 'padding: 0.2em 1.5em 0.2em 0'

# The line under a ruled table's first row and over its last: a gray that shows
# on white and on black alike.
_THIN_LINE = '1px solid #a8a8a8'

# What separates two values on a table row set as a line of text: a muted middle
# dot with about two spaces' width either side. All but the last space are
# non-breaking, so that the email keeps the whole gap rather than collapsing it
# to one space, while a line too long for a narrow screen can still wrap after
# the dot.
_VALUE_SEPARATOR: tuple[CellPiece, ...] = (
  '\N{NO-BREAK SPACE}' * 2,
  Emphasized('\N{MIDDLE DOT}', Emphasis.MUTED),
  '\N{NO-BREAK SPACE} ',
)

# What sets the cell naming a row, such as a board's number, off from the values
# after it on a line: about four spaces' width, kept whole the way the separator
# is.
_NAME_GAP = '\N{NO-BREAK SPACE}' * 3 + ' '

# Set on every suit symbol. Arial Unicode MS, which comes with a Mac, draws a
# suit as tall as a digit. Segoe UI Symbol comes with Windows, and is there for
# the same reason, though its suits are unmeasured. Arial draws them smaller.
# The line height is zero, so that rows with a suit and rows without are equally
# tall.
_SUIT_STYLE = (
  "font-family: 'Arial Unicode MS', 'Segoe UI Symbol', Arial, sans-serif; "
  'line-height: 0'
)

# Added to a suit symbol for Gmail alone. Gmail replaces the symbol with a
# picture of an emoji, drawn 1.2 times as large as the font size. A smaller font
# size brings the picture back to a little over a digit's height, and raising it
# centers it on the digit before it.
#
# Each value sits inside `max()` to hide it from Windows Live Mail, which draws
# the symbol as text and needs no change to it. Live Mail draws mail with
# Internet Explorer's engine, which should skip a style using `max()`, a
# function it doesn't know. The `1px` and `0px` are always the smaller value and
# so change nothing; Gmail is known to accept `max()` in this two-value form.
_GMAIL_SUIT_SIZING = (
  'font-size: max(0.75em, 1px); vertical-align: max(0.23em, 0px)'
)
_GMAIL_DIAMOND_SIZING = (
  'font-size: max(0.84em, 1px); vertical-align: max(0.18em, 0px)'
)

# The page's own sizes for a suit symbol, which it draws as text: a little
# taller than a digit, and lowered to center on it. `!important` lets these
# override the Gmail sizes above while the page is read in a browser. A copy
# made in Chrome still carries the Gmail sizes; other browsers are unchecked.
_PAGE_SUIT_RULES = (
  '.suit { font-size: 1.2em !important; vertical-align: -0.05em !important; } '
  '.diamond { font-size: 1.35em !important; '
  'vertical-align: -0.08em !important; }'
)

# The width kept for a suit symbol in a column of aligned parts, in em of the
# table's text: enough for the widest, Gmail's picture of a diamond.
_SUIT_WIDTH = 1.05

# The red of bad news, and of hearts and diamonds.
_RED = '#d73c36'

# How each emphasis is drawn.
#
# - The gray, the blue, the red and the headings' slate share one brightness, a
#   relative luminance of about 0.18. That is the only brightness at which a
#   color contrasts equally with white and with black, about 4.6 to 1 against
#   each, so each stays readable where a mail program darkens the background in
#   dark mode yet leaves the colors as written. The blue and the red stop a
#   little short of the most saturated colors that brightness allows, so that
#   they read as color rather than glare. The slate is a grayed blue, far enough
#   from the blue that it reads as a heading's color rather than as good news.
# - Bold rather than semibold: none of the page's fonts comes in a semibold, and
#   a font without one draws a weight of 600 as bold.
# - Bold text is also kept whole, since a reader scans for it, so that a
#   contract and its result never break across two lines.
_EMPHASIS_STYLES: Mapping[Emphasis, str] = {
  Emphasis.MUTED: 'color: #767676',
  Emphasis.STRONG: 'font-weight: bold; white-space: nowrap',
  Emphasis.GOOD: 'color: #2d74d8',
  Emphasis.BAD: f'color: {_RED}',
  Emphasis.ASIDE: 'font-style: italic',
  # Small capitals throughout, initials included: `all-small-caps` sets the
  # capitals small too. A mail program without it shows ordinary capitals. The
  # space around a heading is the blocks' and rows' to give, not the run's.
  Emphasis.HEADING: (
    'font-weight: bold; white-space: nowrap; font-size: 1.4em; '
    'color: #5e789c; font-variant: all-small-caps; letter-spacing: 0.04em'
  ),
  Emphasis.BLACK_SUIT: f'{_SUIT_STYLE}; {_GMAIL_SUIT_SIZING}',
  Emphasis.HEART: f'color: {_RED}; {_SUIT_STYLE}; {_GMAIL_SUIT_SIZING}',
  Emphasis.DIAMOND: f'color: {_RED}; {_SUIT_STYLE}; {_GMAIL_DIAMOND_SIZING}',
}

# Every emphasis that marks a suit symbol, and the CSS class `_PAGE_SUIT_RULES`
# sizes the symbol by.
_SUIT_CLASSES: Mapping[Emphasis, str] = {
  Emphasis.BLACK_SUIT: 'suit',
  Emphasis.HEART: 'suit',
  Emphasis.DIAMOND: 'diamond',
}

# How wide each character of a monospaced table is drawn, in em: Menlo's width,
# the widest of the table's fonts.
_MONOSPACED_CHARACTER_WIDTH = 0.602

# Set on each part of an `AlignedParts`, to keep it clear of the next. The gap
# is a margin rather than a space, so that the parts still copy as one word, and
# rather than padding, which Internet Explorer's oldest mode would take out of
# the part's width.
_PART_GAP = 'margin-right: 0.5em'

# Set on every line set as a block of its own. The extra spacing between lines
# helps the eye follow a long run of them across, and a note opened under a line
# by Enter takes the same spacing.
_LINE_STYLE = f'{_FONT}; line-height: 1.4'

# Added to a line set apart from those above it. The margin collapses into the
# one the block above already leaves, so the gap is this wide rather than the
# sum of the two.
_SET_APART = 'margin-top: 1.4em'

# What ends every line set as a block of its own. An editor gives the text typed
# after Enter the style of the character before the caret, so a line ending in
# emphasized text would pass its emphasis on to a reader's note. This character
# has no emphasis and cannot be seen, so a note takes the line's plain style
# instead, and the line looks no different.
#
# A hair space, the thinnest of the spaces, is wide enough for this where a
# zero-width character is not. In Chrome, a click past the end of a line puts
# the caret after a hair space, but before a zero-width character, so that Enter
# carries the zero-width character off into the new line, and a second note
# under the same line takes the line's last emphasis after all.
_PLAIN_LINE_END = '\N{HAIR SPACE}'

# How a line of a table allowing notes holds each cell to its column's width. It
# works in layers, so that a mail program missing a layer loses only what that
# layer adds:
#
# - Each cell is an inline block, set to its column's width. A program without
#   inline blocks, such as Outlook for Windows, sets the cells as plain text,
#   where the gaps and separators written between them still part them, and the
#   line reads as it would unaligned.
# - The held second column draws its dots with a flex layout, inside its block.
#   A program without flex layout, such as Gmail's apps showing mail from
#   another provider's account, leaves the block its width, so the columns still
#   line up, only without the dots.
#
# Every block aligns by its top, so that the rest of a line stays level with the
# first line of a wrapped second column. Every other column is given a minimum
# width rather than a width, and kept from wrapping: Gmail breaks text too wide
# for its box, even mid-word, so a cell wider than estimated widens its own line
# instead.
#
# A column label's line wraps no column, so its label and any heading align by
# their baselines instead, which sets the label's text on the heading's though
# the heading is set larger.
_HELD_STYLE = 'display: inline-block; vertical-align: top'
_FITTED_STYLE = (
  'display: inline-block; vertical-align: top; white-space: nowrap'
)
_ON_BASELINE_STYLE = (
  'display: inline-block; vertical-align: baseline; white-space: nowrap'
)
_DOTS_STYLE = (
  'flex: 1 0 1em; margin-left: 0.4em; border-bottom: 1.5px dotted #a8a8a8'
)

# Arial's character widths, in em, from its published measurements, which
# Helvetica shares. Calibri and Roboto draw narrower, so a column wide enough in
# Arial is wide enough in each of the page's fonts. A character missing here is
# taken to be an em wide, wider than any listed.
_ARIAL_WIDTHS: Mapping[str, float] = {
  **dict.fromkeys("'", 0.191),
  **dict.fromkeys('ijl', 0.222),
  **dict.fromkeys('|', 0.26),
  **dict.fromkeys(' !,./:;I[\\]ft\N{NO-BREAK SPACE}\N{MIDDLE DOT}', 0.278),
  **dict.fromkeys('()-`r{}', 0.333),
  **dict.fromkeys('"', 0.355),
  **dict.fromkeys('*', 0.389),
  **dict.fromkeys('^', 0.469),
  **dict.fromkeys('Jckvsxyz', 0.5),
  **dict.fromkeys('#$0123456789?L_abdeghnopqu\N{FIGURE SPACE}', 0.556),
  **dict.fromkeys('+<=>~\N{MINUS SIGN}', 0.584),
  **dict.fromkeys('FTZ', 0.611),
  **dict.fromkeys('&ABEKPSVXY', 0.667),
  **dict.fromkeys('CDHNRUw', 0.722),
  **dict.fromkeys('GOQ', 0.778),
  **dict.fromkeys('Mm', 0.833),
  **dict.fromkeys('%', 0.889),
  **dict.fromkeys('W', 0.944),
  **dict.fromkeys('@', 1.015),
}


def _block_html(block: Block) -> str:
  """One block as markup: a heading, a paragraph of lines, or a table.

  A table that allows notes between its rows is set as lines of text instead.
  Any line that ends on emphasized text ends on `_PLAIN_LINE_END` as well, so
  that a reader's note typed after it is plain.
  """
  if isinstance(block, Heading):
    heading = _html_of(Emphasized(block.text, Emphasis.HEADING))
    return (
      f'<p style="{_HEADING_PARAGRAPH_STYLE}">{heading}{_PLAIN_LINE_END}</p>'
    )
  if isinstance(block, Paragraph):
    lines = '<br>\n'.join(
      _line_html(line) + _plain_end_after(line) for line in block.lines
    )
    return f'<p style="{_PARAGRAPH_STYLE}">{lines}</p>'
  if block.allows_notes_between_rows:
    return _noted_table_html(block)

  part_widths = _part_widths(block)
  rows = '\n'.join(
    _row_html(row, block, part_widths, thin_line=_thin_line_along(index, block))
    for index, row in enumerate(block.rows)
  )
  return (
    '<table style="border-collapse: collapse; margin: 0 0 1em">\n'
    f'{rows}\n'
    '</table>'
  )


def _thin_line_along(row_index: int, table: Table) -> str:
  """The style of the thin line along a row of `table`, or '' for no line."""
  if not table.is_ruled:
    return ''
  if row_index == 0:
    return f'border-bottom: {_THIN_LINE}'
  if row_index == len(table.rows) - 1:
    return f'border-top: {_THIN_LINE}'
  return ''


def _line_html(line: Line) -> str:
  """One line as markup."""
  if isinstance(line, str):
    return html.escape(line)
  return ''.join(_html_of(piece) for piece in line)


def _plain_end_after(line: Line) -> str:
  """`_PLAIN_LINE_END` for a paragraph line ending on emphasized text, or ''.

  A line ending on plain text needs nothing: a note typed after it is plain
  already.
  """
  ends_emphasized = not isinstance(line, str) and isinstance(
    line[-1] if line else None, Emphasized
  )
  return _PLAIN_LINE_END if ends_emphasized else ''


def _html_of(piece: Piece) -> str:
  """A piece of a line, or of a cell, as markup.

  A placeholder is bracketed and drawn in red, and a link's text is made the
  link itself. A list of links names each in turn, a comma between two, and
  emphasized text is drawn in its emphasis.
  """
  if isinstance(piece, Placeholder):
    return f'<span style="color: red">[{html.escape(piece.text)}]</span>'
  if isinstance(piece, Link):
    return f'<a href="{html.escape(piece.url)}">{html.escape(piece.text)}</a>'
  if isinstance(piece, LinkList):
    return ', '.join(_html_of(link) for link in piece.links)
  if isinstance(piece, Emphasized):
    style = _EMPHASIS_STYLES[piece.emphasis]
    suit_class = _SUIT_CLASSES.get(piece.emphasis)
    opening = f'span class="{suit_class}"' if suit_class else 'span'
    return f'<{opening} style="{style}">{html.escape(piece.text)}</span>'
  return html.escape(piece)


def _noted_table_html(table: Table) -> str:
  """A table allowing notes, as lines of text whose columns line up.

  Each line is a block of its own. An editor's Enter at the end of such a line
  opens a new one under it, which takes the line's font, and the line's last
  character leaves none of its emphasis to what is typed there. At the end of
  one line of a paragraph, Enter would split the paragraph instead, and its
  margin would set the two halves apart.
  """
  # A label counts toward its column's width, as a value would. Its heading
  # counts toward none, running across the columns before the label instead.
  rows = [
    _cells_of(row, len(table.alignments), includes_heading=False)
    for row in table.rows
    if not isinstance(row, FullWidthRow)
  ]
  widths = _column_widths(table, rows)
  markup = '\n'.join(
    f'<div style="{_line_style(row)}">'
    f'{_noted_row_html(row, table, widths)}{_PLAIN_LINE_END}</div>'
    for row in table.rows
  )
  return f'<div style="margin: 0 0 1em">\n{markup}\n</div>'


def _line_style(row: TableRow) -> str:
  """The style of the line a row of a table allowing notes is set as."""
  if isinstance(row, ColumnLabel) and row.is_set_apart:
    return f'{_LINE_STYLE}; {_SET_APART}'
  return _LINE_STYLE


def _column_widths(
  table: Table, rows: Sequence[tuple[Cell, ...]]
) -> Mapping[int, float]:
  """The minimum width in em of each column set to its widest, by its place.

  A column's width counts the separator its cells open with, so that an empty
  cell, which has none, still fills its column.
  """
  widths: dict[int, float] = {}
  for index, column in enumerate(zip(*rows, strict=True)):
    # A held column has its own width.
    if index == 1 and table.second_column_width:
      continue
    opening = (
      _separator_width() if index >= _first_separated_column(table) else 0.0
    )
    widths[index] = opening + max(
      _arial_width(_cell_text(cell)) for cell in column
    )
  return widths


def _separator_width() -> float:
  """How wide the separator between two values is drawn, in em."""
  return _arial_width(''.join(_text_of(piece) for piece in _VALUE_SEPARATOR))


def _first_separated_column(table: Table) -> int:
  """The first column whose cells open with a separator.

  The column after the name, and the column after a held second column, need
  none: a gap sets each off, which the held column's dots lead across.
  """
  return 3 if table.second_column_width else 2


def _arial_width(text: str) -> float:
  """How wide `text` is drawn in Arial at its regular weight, in em.

  The estimate runs 3% over Arial's published measurements, since Arial as some
  systems draw it sets a few characters, such as `+`, a little wider.
  """
  return 1.03 * sum(_ARIAL_WIDTHS.get(character, 1.0) for character in text)


def _noted_row_html(
  row: TableRow, table: Table, widths: Mapping[int, float]
) -> str:
  """One row of a table allowing notes as a line, its cells held to width.

  The first cell names the row, as a board's number does, so a gap alone sets it
  off from the values after it, and a separator stands between each two of those
  values.
  """
  if isinstance(row, FullWidthRow):
    return _html_of(row.content)
  if isinstance(row, ColumnLabel):
    return _column_label_html(row, table, widths)
  name, *values = row
  markup = _fitted_cell_html(_cell_pieces(name), widths[0]) + _NAME_GAP
  for index, value in enumerate(values, start=1):
    if index == 1 and table.second_column_width:
      markup += _held_cell_html(value, table.second_column_width) + _NAME_GAP
      continue
    pieces: tuple[Piece, ...] = _cell_pieces(value)
    if index >= _first_separated_column(table) and _cell_text(value):
      pieces = (*_VALUE_SEPARATOR, *pieces)
    markup += _fitted_cell_html(pieces, widths[index])
  return markup


def _column_label_html(
  label: ColumnLabel, table: Table, widths: Mapping[int, float]
) -> str:
  """A column label as a line, its text over the column's values.

  The cells before and after it are held empty to their widths, so that the
  label lands where its column does. The label starts where the column's values
  do, past the separator they open with, which it leaves out: a separator before
  a label would read as a value. A held column is left blank, without the dots
  that lead across from a value.

  A heading takes the first cell, held to the first column's width rather than
  to at least that width. Its text then runs on past the cell, across the empty
  cells after it, and every cell keeps its place.
  """
  if label.heading:
    markup = (
      f'<span style="{_ON_BASELINE_STYLE}; width: {_in_em(widths[0])}">'
      f'{_line_html(_cell_pieces(label.heading))}</span>'
    )
  else:
    markup = _fitted_cell_html((), widths[0])
  markup += _NAME_GAP
  for index in range(1, len(table.alignments)):
    if index == 1 and table.second_column_width:
      width = _in_em(table.second_column_width)
      markup += f'<span style="{_HELD_STYLE}; width: {width}"></span>'
      markup += _NAME_GAP
    elif index != label.column:
      markup += _fitted_cell_html((), widths[index])
    else:
      indent = (
        _separator_width() if index >= _first_separated_column(table) else 0.0
      )
      markup += (
        f'<span style="{_ON_BASELINE_STYLE}; min-width: '
        f'{_in_em(widths[index] - indent)}; padding-left: {_in_em(indent)}">'
        f'{_line_html(_cell_pieces(label.content))}</span>'
      )
  return markup


def _fitted_cell_html(pieces: tuple[Piece, ...], width: float) -> str:
  """A cell kept on one line, at least as wide as its column."""
  return (
    f'<span style="{_FITTED_STYLE}; min-width: {_in_em(width)}">'
    f'{_line_html(pieces)}</span>'
  )


def _held_cell_html(cell: Cell, width: float) -> str:
  """A cell held to a set width, dots leading across from its text."""
  # The cell's pieces share one wrapper, which the flex layout sets as one item
  # beside the dots, where it would set each piece apart and drop the space
  # between two. The wrapper is styled, though its style is flex's default: a
  # page copied into Gmail loses a span with no style of its own.
  return (
    f'<span style="{_HELD_STYLE}; width: {_in_em(width)}">'
    '<span style="display: flex; align-items: baseline">'
    f'<span style="flex: 0 1 auto">{_line_html(_cell_pieces(cell))}</span>'
    f'<span style="{_DOTS_STYLE}"></span>'
    '</span></span>'
  )


def _in_em(width: float) -> str:
  """A width in em, rounded up to the hundredth, so as never to fall short."""
  return f'{math.ceil(width * 100) / 100:g}em'


def _monospaced_width(value: CellValue) -> float:
  """The width a value needs in a monospaced table, in em.

  Every character is as wide as the next, but for a suit symbol, which is wider.
  """
  return sum(
    _SUIT_WIDTH
    if isinstance(piece, Emphasized) and piece.emphasis in _SUIT_CLASSES
    else _MONOSPACED_CHARACTER_WIDTH * len(_text_of(piece))
    for piece in _cell_pieces(value)
  )


def _part_widths(table: Table) -> Sequence[Sequence[float]]:
  """For each column, the width in em of each part of its `AlignedParts`.

  Each part is as wide as its widest value in the column, and a column holding
  no `AlignedParts` has no widths.
  """
  widths: list[Sequence[float]] = []
  for column in range(len(table.alignments)):
    cells = [row[column] for row in table.rows if isinstance(row, tuple)]
    split_values = [
      cell.parts for cell in cells if isinstance(cell, AlignedParts)
    ]
    # One tuple for each part, holding its value from every row. A column of
    # ordinary cells yields no tuples, and so gets no widths.
    values_by_part = zip(*split_values, strict=True)
    widths.append(
      [
        max(_monospaced_width(value) for value in values)
        for values in values_by_part
      ]
    )
  return widths


def _row_html(
  row: TableRow,
  table: Table,
  part_widths: Sequence[Sequence[float]],
  *,
  thin_line: str,
) -> str:
  """One row of `table` as markup.

  `part_widths` gives, for each column, the width of each part of its
  `AlignedParts`, or nothing for a column holding none. `thin_line` draws a line
  along the row, as `border-top: 1px solid gray` would, or none if ''.
  """
  padding = _RULED_CELL_PADDING if table.is_ruled else _CELL_PADDING
  font = _MONOSPACED_FONT if table.is_monospaced else _FONT
  style = f'{padding}; {_CELL_STYLE}; {font}'
  if thin_line:
    style += f'; {thin_line}'
  if isinstance(row, FullWidthRow):
    # An empty row still holds a line's height, so that it reads as a gap.
    text = _html_of(row.content) or '&nbsp;'
    return (
      f'<tr><td colspan="{len(table.alignments)}" style="{style}">'
      f'{text}</td></tr>'
    )

  # A cell takes no margin, so a label's gap above is padding instead.
  gap = (
    '; padding-top: 1.4em'
    if isinstance(row, ColumnLabel) and row.is_set_apart
    else ''
  )
  cells = ''.join(
    f'<td style="{style}{gap}; text-align: {alignment}">'
    f'{_cell_html(cell, widths)}</td>'
    for cell, alignment, widths in zip(
      _cells_of(row, len(table.alignments)),
      table.alignments,
      part_widths,
      strict=True,
    )
  )
  return f'<tr>{cells}</tr>'


def _cell_html(cell: Cell, part_widths: Sequence[float]) -> str:
  """A table cell as markup, its leading spaces made non-breaking.

  A cell's `nowrap` style drops ordinary spaces at its start, and with them the
  indent they give a row. `part_widths` gives the width to set each part of an
  `AlignedParts` to, and goes unused for any other cell.
  """
  if isinstance(cell, AlignedParts):
    # Aligned by their baselines, since a suit symbol can come from another font
    # with a taller line, and aligning by the tops would then set the contract's
    # parts at different heights. Each part is given a width rather than a
    # minimum width, which Windows Live Mail likely ignores.
    return ''.join(
      f'<span style="{_ON_BASELINE_STYLE}; width: {_in_em(width)}; '
      f'{_PART_GAP}">{_line_html(_cell_pieces(part))}</span>'
      for part, width in zip(cell.parts, part_widths, strict=True)
    )
  if not isinstance(cell, str):
    return ''.join(_html_of(piece) for piece in _cell_pieces(cell))
  text = cell.lstrip(' ')
  indent = '\N{NO-BREAK SPACE}' * (len(cell) - len(text))
  return indent + html.escape(text)
