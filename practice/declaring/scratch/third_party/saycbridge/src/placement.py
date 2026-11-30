# Copyright 2026 Ilya Sherman (ishermandom@)
# SPDX-License-Identifier: MIT

"""A captain who bids a game the KBB's rules would pass below.

The KBB describes hands well in the first rounds, but later, and opposite a
preempt or after a takeout double, it often finds no rule for a hand with game
values and passes by default, or passes by a rule that counted partner at his
minimum. This layer steps in at such a pass, in the spirit of the textbook
captain: knowing roughly what partner holds, it decides whether the partnership
belongs in game and in which strain. It needs only a bid from partner; its own
seat may not have bid yet.

- **Partner's strength**: the KBB's record of what partner's calls showed. A
  limited range counts at its middle; an unlimited one (a forcing bid, "6+") at
  two points above its minimum.
- **Game**: four of a major with an eight-card fit, or with a long, strong major
  of its own, at 25 points, counting support points with a fit; 3NT at 24
  high-card points, less one for a flat hand, with every suit the opponents bid
  stopped; five of a minor at 29.
- **Out of scope**: slams, invitations, and auctions the opponents own. The
  captain only ever raises the partnership to game, and only from a pass.
  Invitations were tried and lost IMPs; see `decision-details.md #captain`.

Our glue, not upstream code: it lives beside `browser_entry.py` because it works
on the KBB's own objects.
"""

from core.call import Call
from core.callhistory import CallHistory
from core.hand import Hand
from core.position import Position
from core.suit import MAJORS, MINORS, SUITS
from kbb.interpreter import BidInterpreter
from kbb.knowledge import Knowledge

# Combined points for game: support points for a suit game, high-card points
# less one for a flat hand in notrump.
MAJOR_GAME_POINTS = 25
NOTRUMP_GAME_POINTS = 24
MINOR_GAME_POINTS = 29

# A partner range wider than this counts as unlimited.
WIDEST_LIMITED_RANGE = 7
# How far above an unlimited partner's minimum to count him.
UNLIMITED_PARTNER_EXTRA = 2

# The rules whose passes the captain may overrule: the default pass, and the
# passes that judged game remote by counting partner at his minimum.
OVERRULABLE_PASS_RULES = frozenset({
    "DefaultPass",
    "SuitGameIsRemote",
    "NotrumpGameIsRemote",
})

GAME_LEVEL_FOR_SUIT = {suit: (4 if suit in MAJORS else 5) for suit in SUITS}
NOTRUMP_STRAIN = 4
SUIT_LETTERS = "CDHS"


def _contract_owner(history: CallHistory) -> Position | None:
    """The seat that made the last contract bid, or None before any bid."""
    owner = None
    position = history.dealer
    for call in history.calls:
        if call.is_contract():
            owner = position
        position = position.lho
    return owner


def _partner_estimate(knowledge: Knowledge) -> float:
    """What partner holds, as a working estimate from his shown range."""
    partner = knowledge.partner
    low, high = partner.min_hcp(), partner.max_hcp()
    if partner.hcp_is_unbounded() or high - low > WIDEST_LIMITED_RANGE:
        return low + UNLIMITED_PARTNER_EXTRA
    return (low + high) / 2


def _fit_suits(hand: Hand, knowledge: Knowledge) -> list[int]:
    """Suits in which the partnership is known to hold eight or more cards."""
    return [
        suit
        for suit in SUITS
        if hand.length_of_suit(suit) + knowledge.partner.min_length(suit) >= 8
    ]


def _is_self_sufficient(hand: Hand, suit: int) -> bool:
    """Whether the suit makes good trumps opposite a small doubleton.

    Seven cards, or six headed by two of the top three honors.
    """
    length = hand.length_of_suit(suit)
    top_honors = sum(rank in "AKQ" for rank in hand.cards_by_suit[suit])
    return length >= 7 or (length == 6 and top_honors >= 2)


def _suit_points(hand: Hand, knowledge: Knowledge, trump: int) -> int:
    """The hand's worth for play in `trump`: support points when shorter."""
    if hand.length_of_suit(trump) < knowledge.partner.min_length(trump):
        return hand.support_points(trump)
    return hand.length_points()


def _has_stoppers_for_notrump(hand: Hand, knowledge: Knowledge) -> bool:
    """Whether the hand stops every suit the opponents bid, and isn't wild."""
    for suit in knowledge.their_bid_suits():
        if not hand.has_third_round_stopper(suit):
            return False
    lengths = hand.suit_lengths()
    return 0 not in lengths and lengths.count(1) <= 1


def _game_call(hand: Hand, knowledge: Knowledge) -> Call | None:
    """The game the partnership belongs in, or None if it isn't game-going."""
    partner_points = _partner_estimate(knowledge)
    fits = _fit_suits(hand, knowledge)

    major_fits = [suit for suit in fits if suit in MAJORS] or [
        suit for suit in MAJORS if _is_self_sufficient(hand, suit)
    ]
    if major_fits:
        trump = max(
            major_fits,
            key=lambda suit: hand.length_of_suit(suit)
            + knowledge.partner.min_length(suit),
        )
        if _suit_points(hand, knowledge, trump) + partner_points >= MAJOR_GAME_POINTS:
            return Call.from_string(f"4{SUIT_LETTERS[trump]}")
        return None

    notrump_points = hand.high_card_points() - (1 if hand.is_flat() else 0)
    if (
        notrump_points + partner_points >= NOTRUMP_GAME_POINTS
        and _has_stoppers_for_notrump(hand, knowledge)
    ):
        return Call.from_string("3N")

    minor_fits = [suit for suit in fits if suit in MINORS]
    for trump in minor_fits:
        if _suit_points(hand, knowledge, trump) + partner_points >= MINOR_GAME_POINTS:
            return Call.from_string(f"5{SUIT_LETTERS[trump]}")
    return None


def _is_game_or_higher(call: Call) -> bool:
    """Whether a contract bid is game or above."""
    if call.strain == NOTRUMP_STRAIN:
        return call.level >= 3
    return call.level >= GAME_LEVEL_FOR_SUIT[call.strain]


def captain_call(hand: Hand, history: CallHistory) -> Call | None:
    """A game bid to make in place of a pass, or None to let the pass stand.

    Steps in only when the partnership owns the auction below game and partner
    has bid; see the module docstring for how it judges.
    """
    owner = _contract_owner(history)
    me = history.position_to_call()
    if owner is None or owner not in (me, me.partner):
        return None
    last_contract = history.last_contract()
    if _is_game_or_higher(last_contract):
        return None

    knowledge, _ = BidInterpreter().knowledge_from_history(history)
    if knowledge is None:
        return None
    # The captain needs a bid from partner to judge by; its own seat may not
    # have bid yet, as when answering a preempt or advancing a double.
    if knowledge.partner.last_call is None:
        return None
    if not any(call.is_contract() for call in history.calls_by(me.partner)):
        return None

    game = _game_call(hand, knowledge)
    if game is None or not history.is_legal_call(game):
        return None
    return game
