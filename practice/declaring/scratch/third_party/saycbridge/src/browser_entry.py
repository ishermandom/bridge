# Copyright 2026 Ilya Sherman (ishermandom@)
# SPDX-License-Identifier: MIT

"""JSON-in, JSON-out bidding with the vendored SAYC Knowledge Based Bidder.

The declarer-play trainer runs this module under Pyodide. The JavaScript side
sends a deal as a JSON string, robots bid all four hands with the KBB, and the
reply carries the auction plus what that auction publicly showed about each
seat. Keeping the boundary to JSON strings means the JavaScript side never holds
Python objects.

The auction loop mirrors the original SAYC Bridge web server
(`dist/gae/handlers/bidder_handler.py` upstream): when the KBB finds no call for
a position, the seat passes. This module records each such fallback, and it also
turns an exception inside the KBB into a recorded pass, so that no legal deal
makes `bid_deal` raise.

Example request and (abridged) reply:

```json
{"dealer": "N", "vulnerability": "None",
 "hands": {"N": "AKQ2.T98.765.432", "E": "...", "S": "...", "W": "..."}}

{"calls": [{"seat": "N", "call": "1C", "rule": "MinorOpen",
            "explanation": "12–21 HCP · 3+♣",
            "fallback": null, "error": null}, ...],
 "knowledge": {"N": {"hcp": [12, 21],
                     "lengths": {"S": [0, 4], "H": [0, 4], ...},
                     "honors": {"S": null, "H": null, ...},
                     "balanced": false}, ...},
 "knowledge_error": null}
```
"""

import dataclasses
import enum
import json
import traceback
from collections.abc import Mapping, Sequence
from typing import TypedDict

from core.call import Call, Pass
from core.callhistory import CallHistory, Vulnerability
from core.hand import Hand
from core.position import POSITIONS, Position
from core.suit import CLUBS, DIAMONDS, HEARTS, NOTRUMP, SPADES, suit_char
from kbb.bidder import CallSelection, KnowledgeBasedBidder
from kbb.handconstraints import HonorConstraint
from kbb.interpreter import BidInterpreter
from kbb.knowledge import PositionKnowledge
from placement import OVERRULABLE_PASS_RULES, captain_call

# PBN lists a hand's suits as spades.hearts.diamonds.clubs.
PBN_SUIT_ORDER = (SPADES, HEARTS, DIAMONDS, CLUBS)
RANKS = "AKQJT98765432"

# The request's vulnerability names, mapped to the KBB's.
VULNERABILITY_NAMES = {"None": "None", "NS": "N-S", "EW": "E-W", "Both": "Both"}


class Fallback(enum.Enum):
    """Why a call came from somewhere other than a KBB rule."""

    # The KBB found no call consistent with the hand; the original program
    # passed in this case.
    NO_RULE = "no_rule"
    # The KBB raised while choosing a call; the original server would have
    # failed the request instead.
    ERROR = "error"
    # Not a pass: the captain in `placement.py` bid game where the KBB would
    # have passed.
    PLACEMENT = "placement"
    # A pass of partner's captain's game, made without consulting the KBB.
    PARTNER_PLACED = "partner_placed"


class CallRecord(TypedDict):
    """The reply's entry for one call."""

    seat: str
    call: str
    # The KBB rule that chose the call, or None on a fallback.
    rule: str | None
    explanation: str | None
    # A `Fallback` value when the seat passed by fallback, else None.
    fallback: str | None
    # The traceback, when `fallback` is `Fallback.ERROR`.
    error: str | None


class SeatKnowledge(TypedDict):
    """What the auction publicly showed about one seat's hand.

    Ranges are inclusive `[min, max]`; per-suit entries are keyed by suit
    letter, spades first.
    """

    hcp: list[int]
    lengths: dict[str, list[int]]
    # The honors each suit must hold, as a `HONOR_REQUIREMENT_NAMES` value, or
    # None when the auction showed none.
    honors: dict[str, str | None]
    # Whether the hand is balanced: at most one doubleton, on top of the 2-5
    # cards per suit that `lengths` already shows.
    balanced: bool


def _hand_from_pbn(seat: str, pbn_hand: str) -> Hand:
    """Parse one PBN hand such as `AKQ2.T98.765.432` into a KBB `Hand`.

    Raises `ValueError` naming the seat when the hand is malformed.
    """
    suit_holdings = pbn_hand.split(".")
    if len(suit_holdings) != len(PBN_SUIT_ORDER):
        raise ValueError(f"hand {seat} needs four dot-separated suits: {pbn_hand!r}")
    for holding in suit_holdings:
        if any(rank not in RANKS for rank in holding) or len(set(holding)) != len(holding):
            raise ValueError(f"hand {seat} has a bad suit {holding!r}: {pbn_hand!r}")
    if sum(map(len, suit_holdings)) != 13:
        raise ValueError(f"hand {seat} does not hold 13 cards: {pbn_hand!r}")

    # The KBB indexes a hand's suits by suit number, clubs first.
    cards_by_suit = [""] * len(PBN_SUIT_ORDER)
    for suit, holding in zip(PBN_SUIT_ORDER, suit_holdings):
        cards_by_suit[suit] = holding
    return Hand(cards_by_suit)


def _parse_request(request: object) -> tuple[CallHistory, Sequence[Hand]]:
    """Return an empty auction and the hands indexed by seat, from a request.

    Raises `ValueError` when the request is not a legal deal.
    """
    if not isinstance(request, Mapping):
        raise ValueError(f"request must be a JSON object: {request!r}")
    dealer_char = request.get("dealer")
    if dealer_char not in ("N", "E", "S", "W"):
        raise ValueError(f"dealer must be one of N, E, S, W: {dealer_char!r}")
    vulnerability_name = request.get("vulnerability")
    if vulnerability_name not in VULNERABILITY_NAMES:
        raise ValueError(f"vulnerability must be one of {list(VULNERABILITY_NAMES)}: {vulnerability_name!r}")

    pbn_hands = request.get("hands")
    if (
        not isinstance(pbn_hands, Mapping)
        or set(pbn_hands) != {"N", "E", "S", "W"}
        or not all(isinstance(pbn_hand, str) for pbn_hand in pbn_hands.values())
    ):
        raise ValueError(f"hands must map each of N, E, S, W to a PBN hand: {pbn_hands!r}")
    hands = [_hand_from_pbn(position.char, pbn_hands[position.char]) for position in POSITIONS]
    distinct_cards = {(suit, rank) for hand in hands for suit in range(4) for rank in hand.cards_in_suit(suit)}
    if len(distinct_cards) != 52:
        raise ValueError(f"the four hands repeat a card: {dict(pbn_hands)!r}")

    history = CallHistory(
        dealer=Position.from_char(dealer_char),
        vulnerability=Vulnerability(VULNERABILITY_NAMES[vulnerability_name]),
    )
    return history, hands


# Plain names for the KBB's conventional calls, keyed by semantic-bid class.
CONVENTION_NAMES = {
    "Stayman": "Stayman: asks for a four-card major",
    "JacobyTransfer": "Transfer",
    "Jacoby2N": "Jacoby 2NT: a game-forcing raise",
    "Jordan": "Jordan 2NT: a limit raise or better",
    "StrongTwoClubs": "Strong, artificial, and forcing",
    "Blackwood": "Blackwood: asks for aces",
    "Gerber": "Gerber: asks for aces",
    "MichaelsCuebid": "Michaels: a two-suited hand",
    "MichaelsMinorRequest": "Asks which minor",
    "UnusualNotrump": "Unusual notrump: both lower suits",
    "TwoSpadesPuppet": "Asks partner to bid 3\N{BLACK CLUB SUIT}",
    "FourthSuitForcing": "Fourth suit forcing",
    "TwoNotrumpFeatureRequest": "Asks for a feature",
    "TakeoutDouble": "Takeout double",
    "NegativeDouble": "Negative double",
    "PenaltyDouble": "Penalty double",
    "LeadDirectingDouble": "Lead-directing double",
}

SUIT_SYMBOLS = {
    SPADES: "\N{BLACK SPADE SUIT}",
    HEARTS: "\N{BLACK HEART SUIT}",
    DIAMONDS: "\N{BLACK DIAMOND SUIT}",
    CLUBS: "\N{BLACK CLUB SUIT}",
}
# The KBB's upper bound for a seat it has no point information about.
MOST_POINTS = 37


def _points_text(low: int, high: int) -> str | None:
    """A point range for people: `12–14 HCP`, `6+ HCP`, `up to 16 HCP`."""
    if low <= 0 and high >= MOST_POINTS:
        return None
    if high >= MOST_POINTS:
        return f"{low}+ HCP"
    if low <= 0:
        return f"up to {high} HCP"
    if low == high:
        return f"{low} HCP"
    return f"{low}\N{EN DASH}{high} HCP"


def _length_text(suit: int, low: int, high: int) -> str | None:
    """A suit-length range worth showing: `5+♥`, `4♠`, `≤1♣`; else None."""
    symbol = SUIT_SYMBOLS[suit]
    if low >= 3:
        return f"{low}{symbol}" if low == high else f"{low}+{symbol}"
    if high <= 1:
        return f"\N{LESS-THAN OR EQUAL TO}{high}{symbol}"
    return None


def _explanation(selection: CallSelection) -> str | None:
    """What a chosen call shows, in plain words for the auction display.

    Names a conventional call, then summarizes everything the caller has shown
    so far: points, the suits with length, and balanced shape. For example, a
    1NT opening reads `15–17 HCP · balanced`, and Stayman reads `Stayman: asks
    for a four-card major · 8+ HCP`. A pass that shows nothing has none.
    """
    knowledge = selection.hand_knowledge
    if knowledge is None:
        return None
    parts: list[str] = []
    convention = CONVENTION_NAMES.get(type(knowledge.last_call).__name__)
    if convention:
        parts.append(convention)
    points = _points_text(*knowledge.hcp_range_tuple())
    if points:
        parts.append(points)
    for suit in PBN_SUIT_ORDER:
        length = _length_text(suit, knowledge.min_length(suit), knowledge.max_length(suit))
        if length:
            parts.append(length)
    if knowledge.is_balanced():
        parts.append("balanced")
    return " \N{MIDDLE DOT} ".join(parts) or None


def _call_record(
    position: Position,
    call: Call,
    selection: CallSelection | None,
    fallback: Fallback | None,
    error: str | None,
) -> CallRecord:
    """Return the reply's entry for one call."""
    has_rule = selection is not None and selection.rule is not None and fallback is None
    explanation = _explanation(selection) if has_rule else None
    if fallback == Fallback.PLACEMENT:
        explanation = PLACEMENT_EXPLANATION
    elif fallback == Fallback.PARTNER_PLACED:
        explanation = PARTNER_PLACED_EXPLANATION
    return {
        "seat": position.char,
        "call": call.name,
        "rule": selection.rule.name if has_rule else None,
        "explanation": explanation,
        "fallback": fallback.value if fallback else None,
        "error": error,
    }


# The KBB's honor requirements, by the names the reply gives them. The KBB
# checks each one when choosing a call; `kbb/bidder.py` `_honors_match_suit`
# says exactly what each requires. Its weakest, a "fourth-round stopper", is
# left out: any five-card suit meets it, and over 1,000 deals real hands broke
# it about one time in nine.
HONOR_REQUIREMENT_NAMES = {
    HonorConstraint.THIRD_ROUND_STOPPER: "third_round_stopper",
    HonorConstraint.THREE_OF_TOP_FIVE: "three_of_top_five",
    HonorConstraint.TWO_OF_TOP_THREE: "two_of_top_three",
}


def _seat_knowledge(position_knowledge: PositionKnowledge) -> SeatKnowledge:
    """Return what the auction publicly showed about one seat's hand."""
    return {
        "hcp": list(position_knowledge.hcp_range_tuple()),
        "lengths": {
            suit_char(suit): [position_knowledge.min_length(suit), position_knowledge.max_length(suit)]
            for suit in PBN_SUIT_ORDER
        },
        "honors": {
            suit_char(suit): HONOR_REQUIREMENT_NAMES.get(position_knowledge.min_honors(suit))
            for suit in PBN_SUIT_ORDER
        },
        "balanced": bool(position_knowledge.is_balanced()),
    }


PLACEMENT_EXPLANATION = "To play: game, on the partnership's combined values."
PARTNER_PLACED_EXPLANATION = "Accepts partner's choice of game."


def _captain_call_or_none(hand: Hand, history: CallHistory) -> Call | None:
    """The captain's game bid in place of a pass, or None.

    Like the KBB itself, the captain reads the auction with the KBB's
    interpreter, so an unusual auction can make it raise; the pass then stands.
    """
    try:
        return captain_call(hand, history)
    except Exception:
        return None


@dataclasses.dataclass(frozen=True)
class _Choice:
    """One seat's call and where it came from, as `CallRecord` reports it."""

    call: Call
    selection: CallSelection | None
    fallback: Fallback | None
    error: str | None


def _choose_call(bidder: KnowledgeBasedBidder, hand: Hand, history: CallHistory) -> _Choice:
    """The KBB's call for the hand, overruled by the captain where it may be."""
    # The KBB is a large rule engine whose internal assertions can fire on
    # unusual auctions; any failure becomes a recorded pass.
    try:
        selection = bidder.call_selection_for(hand, history)
    except Exception:
        return _Choice(Pass(), None, Fallback.ERROR, traceback.format_exc())

    if selection.call is None:
        fallback = Fallback.NO_RULE
    else:
        is_overrulable_pass = (
            selection.call.is_pass() and selection.rule is not None and selection.rule.name in OVERRULABLE_PASS_RULES
        )
        if not is_overrulable_pass:
            return _Choice(selection.call, selection, None, None)
        fallback = None
    game = _captain_call_or_none(hand, history)
    if game is not None:
        return _Choice(game, selection, Fallback.PLACEMENT, None)
    return _Choice(Pass(), selection, fallback, None)


def _partner_captain_call(calls: Sequence[CallRecord], history: CallHistory) -> Call | None:
    """Partner's captain's call, when it was the last bid and the opponent passed."""
    if len(calls) < 2:
        return None
    captain_record = calls[-2]
    if captain_record["fallback"] != Fallback.PLACEMENT.value or not history.calls[-1].is_pass():
        return None
    return Call.from_string(captain_record["call"])


def _choose_call_after_captain(
    bidder: KnowledgeBasedBidder, hand: Hand, history: CallHistory, placed_call: Call
) -> _Choice:
    """The call over partner's captain's game.

    A suit game is to play, but partner's rules may read it as something else,
    a new suit opposite a preempt say, and bid on, so this seat passes. 3NT stays
    open to correction: the KBB pulls it to four of a major when it knows of a
    fit the captain didn't, which usually gains.
    """
    if placed_call.strain != NOTRUMP:
        return _Choice(Pass(), None, Fallback.PARTNER_PLACED, None)
    return _choose_call(bidder, hand, history)


def bid_deal(request_json: str) -> str:
    """Bid all four hands of a deal with the KBB and return the auction as JSON.

    The request names the dealer, the vulnerability, and each seat's PBN hand;
    the module docstring shows the exact shape. The reply lists each call with
    the rule that chose it, and gives each seat's `knowledge`: the point range
    and suit-length ranges the finished auction publicly showed. That knowledge
    comes from interpreting the calls alone, never from the hands.

    Raises `ValueError` only for a request that is not a legal deal.
    """
    history, hands = _parse_request(json.loads(request_json))
    bidder = KnowledgeBasedBidder()
    calls: list[CallRecord] = []
    while not history.is_complete():
        position = history.position_to_call()
        hand = hands[position.index]
        placed_call = _partner_captain_call(calls, history)
        if placed_call is None:
            choice = _choose_call(bidder, hand, history)
        else:
            choice = _choose_call_after_captain(bidder, hand, history, placed_call)
        calls.append(_call_record(position, choice.call, choice.selection, choice.fallback, choice.error))
        history.calls.append(choice.call)

    # Should interpreting the finished auction fail, every seat is reported as
    # unconstrained, which keeps layout sampling sound at the cost of precision.
    knowledge_error = None
    try:
        knowledge, _ = BidInterpreter().knowledge_from_history(history)
        # The KBB rotates knowledge to the seat whose turn would be next.
        seats = knowledge.absolute_positions(me_position=history.position_to_call())
    except Exception:
        knowledge_error = traceback.format_exc()
        seats = [PositionKnowledge() for _ in POSITIONS]
    return json.dumps({
        "calls": calls,
        "knowledge": {position.char: _seat_knowledge(seats[position.index]) for position in POSITIONS},
        "knowledge_error": knowledge_error,
    })
