# Copyright 2026 Ilya Sherman (ishermandom@)
# SPDX-License-Identifier: MIT
"""What a leader could tell about the hidden hands, board by board.

A lead simulation deals the three hands the leader could not see, and keeps only
the deals the auction allows. What the auction allows is a rule per hidden hand:
the 1NT opener holds a good 14 to 17, balanced; the partner who passed a
transfer holds no diamonds worth asking for. The rules here were settled with
the player one board at a time, by talking each auction through.

Calls recur from board to board — a 1NT opening, a takeout double of a weak two
— and as they do, their rules can move into shared functions named for the call.
Those are the start of a table of call meanings, from which a board's rules
could be drafted for the player to correct rather than written from scratch.

Each entry is found by the session's date and the board's number, and names the
leader's hand: two sessions on one date can share a board number, and the hand
lets a caller refuse an entry that has reached the wrong deal.
"""

import dataclasses
import datetime
from collections.abc import Callable, Mapping, Sequence

from session_analysis.enums import Direction, Rank, Suit
from session_analysis.models import Hand
from session_analysis.unreviewed.hand_evaluation import (
  high_card_points,
  is_balanced,
  losers,
  ranks_in_suit,
  suit_length,
  suit_quality,
  total_points,
)

# Whether a hand dealt to one hidden seat fits what the auction said of it.
HandRule = Callable[[Hand], bool]


@dataclasses.dataclass(frozen=True)
class BoardInferences:
  """The rules one board's auction sets on each hand the leader could not see.

  For example, on 2026-12-07 board 7 the rule for South, who opened 1NT and
  later bid 3♥, accepts a balanced 16 with four hearts.
  """

  date: datetime.date
  board: int
  # The leader's hand, as `notation.written_hand` writes it.
  leader_hand: str
  # A rule for each of the three hidden seats.
  rules: Mapping[Direction, HandRule]


def find_inferences(
  settled: Sequence[BoardInferences], date: datetime.date, board: int
) -> BoardInferences | None:
  """The entry for a board of the session on `date`, or None if none is kept."""
  return next(
    (entry for entry in settled if entry.date == date and entry.board == board),
    None,
  )


def _would_double_for_the_lead(hand: Hand, suit: Suit) -> bool:
  """Whether the hand holds what a lead-directing double of `suit` asks for.

  Length and strength together, in touching honors: five or more headed by AK,
  KQ or QJT, or four headed by AKQ or KQJ. A tenace such as AQ or KJ asks for
  nothing, since the lead would come through the declarer's side, nor does a
  long weak suit or a short strong one.
  """
  head = ''.join(rank.value for rank in ranks_in_suit(hand.cards, suit))
  if len(head) >= 5 and head.startswith(('AK', 'KQ', 'QJT')):
    return True
  return len(head) >= 4 and head.startswith(('AKQ', 'KQJ'))


def _shortest_side_suit(hand: Hand, trumps: Suit) -> int:
  """The length of the hand's shortest suit other than `trumps`."""
  return min(suit_length(hand, suit) for suit in Suit if suit is not trumps)


# --- 2026-12-07 board 7 ---
#
# West led against 3♥ by South, all vulnerable:
#
#   S 1NT   W pass   N 2♦ (transfer)   E pass
#   S 2♥    W pass   N pass            E double
#   S pass  W 2♠     N 2NT             E pass
#   S 3♥    all pass
#
# TODO: name these after the call, rather than the board, once a second
# session's boards join and the board numbers alone no longer tell them apart.


def _board_7_south(hand: Hand) -> bool:
  """A good 14 to 17 balanced, and 3♥ later showed three or more hearts."""
  return (
    14 <= high_card_points(hand) <= 17
    and is_balanced(hand)
    and suit_length(hand, Suit.HEARTS) >= 3
  )


def _board_7_north(hand: Hand) -> bool:
  """A transfer to hearts, a pass of 2♥, then 2NT showing some values.

  Six to eight total points, counting length, with five or more hearts.
  """
  return suit_length(hand, Suit.HEARTS) >= 5 and 6 <= total_points(hand) <= 8


def _board_7_east(hand: Hand) -> bool:
  """A balancing double of 2♥, after passing the 2♦ transfer.

  The double has no point floor: whatever the other hands leave, since a weak
  doubler means a strong partner. Short in hearts, with spades to offer, and no
  diamond holding worth a lead-directing double of 2♦.
  """
  return (
    suit_length(hand, Suit.HEARTS) <= 2
    and suit_length(hand, Suit.SPADES) >= 3
    and not _would_double_for_the_lead(hand, Suit.DIAMONDS)
  )


# --- 2026-12-07 board 16 ---
#
# East led against 5♣ doubled by North, East-West vulnerable:
#
#   W 1♦     N 2♣    E 2♠    S 3♣
#   W 3♠     N 4♣    E 4♠    S pass
#   W pass   N 5♣    E double


def _board_16_west(hand: Hand) -> bool:
  """1♦ with a 15-17 1NT available, then 3♠ from a minimum or intermediate.

  Eleven to seventeen points, the 15-17 hands unbalanced. Four or more diamonds,
  or three only from 4-4-3-2; no five-card heart suit unless the diamonds are
  longer; three or four spades.
  """
  points = high_card_points(hand)
  diamonds = suit_length(hand, Suit.DIAMONDS)
  hearts = suit_length(hand, Suit.HEARTS)
  return (
    11 <= points <= 17
    and not (points >= 15 and is_balanced(hand))
    and (
      diamonds >= 4 or (diamonds == 3 and suit_length(hand, Suit.CLUBS) <= 2)
    )
    and (hearts <= 4 or diamonds > hearts)
    and 3 <= suit_length(hand, Suit.SPADES) <= 4
  )


def _board_16_north(hand: Hand) -> bool:
  """A two-level 2♣ overcall, then a 5♣ sacrifice.

  Five or more clubs with a suit quality of 7, the floor at favorable
  vulnerability; eight to sixteen points; extra shape or strength for the
  sacrifice; and short or weak in spades.
  """
  points = high_card_points(hand)
  clubs = suit_length(hand, Suit.CLUBS)
  spades = ranks_in_suit(hand.cards, Suit.SPADES)
  return (
    clubs >= 5
    and suit_quality(hand, Suit.CLUBS) >= 7
    and 8 <= points <= 16
    and (
      clubs >= 6 or _shortest_side_suit(hand, Suit.CLUBS) <= 1 or points >= 14
    )
    and (len(spades) <= 2 or not {Rank.ACE, Rank.KING} & set(spades))
  )


def _board_16_south(hand: Hand) -> bool:
  """A simple raise to 3♣, short of a cue bid: three or more, at most 9."""
  return suit_length(hand, Suit.CLUBS) >= 3 and high_card_points(hand) <= 9


# --- 2026-12-07 board 18 ---
#
# East led against 4♦ by North, North-South vulnerable:
#
#   E 2♥   S double   W 3♥   N 4♦
#   all pass


def _board_18_south(hand: Hand) -> bool:
  """A takeout double of a weak 2♥, then a pass of 4♦.

  At most two hearts, and at least two of each minor. Four or five spades, or
  three only with extra strength. Short of opening values only when very
  shapely, and at most 17, having passed.
  """
  points = high_card_points(hand)
  spades = suit_length(hand, Suit.SPADES)
  return (
    suit_length(hand, Suit.HEARTS) <= 2
    and suit_length(hand, Suit.DIAMONDS) >= 2
    and suit_length(hand, Suit.CLUBS) >= 2
    and (4 <= spades <= 5 or (spades == 3 and points >= 15))
    and (points >= 12 or losers(hand) <= 7)
    and points <= 17
  )


def _board_18_west(hand: Hand) -> bool:
  """A raise of the weak 2♥ to 3♥ over the double, short of a jump to 4♥.

  Three hearts when preemptive, at any strength up to ten points; two, or the
  bare ace, when expecting to make it, with seven to ten. Four would have jumped
  to game, not vulnerable.
  """
  hearts = ranks_in_suit(hand.cards, Suit.HEARTS)
  points = high_card_points(hand)
  if len(hearts) == 3:
    return points <= 10
  if len(hearts) == 2 or tuple(hearts) == (Rank.ACE,):
    return 7 <= points <= 10
  return False


def _board_18_north(hand: Hand) -> bool:
  """A free 4♦ over 3♥, rather than bidding spades.

  Fewer than three spades, or three poor ones; five or more diamonds; at most
  eleven points; and either strength or shape to justify the free bid.
  """
  points = high_card_points(hand)
  diamonds = suit_length(hand, Suit.DIAMONDS)
  spades = ranks_in_suit(hand.cards, Suit.SPADES)
  return (
    (
      len(spades) <= 2
      or (len(spades) == 3 and not {Rank.ACE, Rank.KING} & set(spades))
    )
    and diamonds >= 5
    and points <= 11
    and (
      points >= 9
      or diamonds >= 6
      or _shortest_side_suit(hand, Suit.DIAMONDS) <= 1
    )
  )


SETTLED: Sequence[BoardInferences] = (
  BoardInferences(
    date=datetime.date(2026, 12, 7),
    board=7,
    leader_hand='AQT8.J86.JT2.Q76',
    rules={
      Direction.SOUTH: _board_7_south,
      Direction.NORTH: _board_7_north,
      Direction.EAST: _board_7_east,
    },
  ),
  BoardInferences(
    date=datetime.date(2026, 12, 7),
    board=16,
    leader_hand='98763.AJ964.Q8.Q',
    rules={
      Direction.WEST: _board_16_west,
      Direction.NORTH: _board_16_north,
      Direction.SOUTH: _board_16_south,
    },
  ),
  BoardInferences(
    date=datetime.date(2026, 12, 7),
    board=18,
    leader_hand='982.KQT972.QT.Q2',
    rules={
      Direction.SOUTH: _board_18_south,
      Direction.WEST: _board_18_west,
      Direction.NORTH: _board_18_north,
    },
  ),
)
