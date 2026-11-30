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
            "explanation": "Likely has no 5-card major. 12-21 hcp, 3+C (opening, opened)",
            "fallback": null, "error": null}, ...],
 "knowledge": {"N": {"hcp": [12, 21],
                     "lengths": {"S": [0, 4], "H": [0, 4], ...}}, ...},
 "knowledge_error": null}
```
"""

import enum
import json
import traceback
from collections.abc import Mapping, Sequence
from typing import TypedDict

from core.call import Call, Pass
from core.callhistory import CallHistory, Vulnerability
from core.hand import Hand
from core.position import POSITIONS, Position
from core.suit import CLUBS, DIAMONDS, HEARTS, SPADES, suit_char
from kbb.bidder import CallSelection, KnowledgeBasedBidder
from kbb.interpreter import BidInterpreter
from kbb.knowledge import PositionKnowledge
from placement import OVERRULABLE_PASS_RULES, captain_call

# PBN lists a hand's suits as spades.hearts.diamonds.clubs.
PBN_SUIT_ORDER = (SPADES, HEARTS, DIAMONDS, CLUBS)
RANKS = "AKQJT98765432"

# The request's vulnerability names, mapped to the KBB's.
VULNERABILITY_NAMES = {"None": "None", "NS": "N-S", "EW": "E-W", "Both": "Both"}

# The KBB's summary for a seat it knows nothing about.
UNKNOWN_HAND_SUMMARY = "?"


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
    """One seat's publicly shown ranges, each an inclusive `[min, max]`."""

    hcp: list[int]
    # Keyed by suit letter, spades first.
    lengths: dict[str, list[int]]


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


def _explanation(selection: CallSelection) -> str | None:
    """Describe what a chosen call shows, as plain text, or None.

    Joins the rule's own explanation, when it has one, with the KBB's summary of
    everything the caller is now known to hold, which is what the original web
    interface displayed. For example, a 1NT opening reads `15-17 hcp, 2-5C 2-5D
    2-5H 2-5S (opening, opened, nt)`.
    """
    parts: list[str] = []
    rule_explanation = selection.rule.explanation_for_bid(selection.call)
    if rule_explanation:
        parts.append(rule_explanation)
    if selection.hand_knowledge is not None:
        summary = selection.hand_knowledge.pretty_one_line(include_last_call_name=False)
        if summary != UNKNOWN_HAND_SUMMARY:
            parts.append(summary)
    return " ".join(parts) or None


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
    return {
        "seat": position.char,
        "call": call.name,
        "rule": selection.rule.name if has_rule else None,
        "explanation": explanation,
        "fallback": fallback.value if fallback else None,
        "error": error,
    }


def _seat_knowledge(position_knowledge: PositionKnowledge) -> SeatKnowledge:
    """Return one seat's publicly shown point range and suit-length ranges."""
    return {
        "hcp": list(position_knowledge.hcp_range_tuple()),
        "lengths": {
            suit_char(suit): [position_knowledge.min_length(suit), position_knowledge.max_length(suit)]
            for suit in PBN_SUIT_ORDER
        },
    }


PLACEMENT_EXPLANATION = "To play: game, on the partnership's combined values."


def _captain_call_or_none(hand: Hand, history: CallHistory) -> Call | None:
    """The captain's game bid in place of a pass, or None.

    Like the KBB itself, the captain reads the auction with the KBB's
    interpreter, so an unusual auction can make it raise; the pass then
    stands.
    """
    try:
        return captain_call(hand, history)
    except Exception:
        return None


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
        fallback = None
        error = None
        # The KBB is a large rule engine whose internal assertions can fire on
        # unusual auctions; any failure becomes a recorded pass.
        try:
            selection = bidder.call_selection_for(hands[position.index], history)
        except Exception:
            selection = None
            fallback = Fallback.ERROR
            error = traceback.format_exc()
        if fallback is None and selection.call is None:
            fallback = Fallback.NO_RULE
        call = Pass() if fallback else selection.call
        is_overrulable_pass = fallback == Fallback.NO_RULE or (
            fallback is None
            and call.is_pass()
            and selection.rule is not None
            and selection.rule.name in OVERRULABLE_PASS_RULES
        )
        if is_overrulable_pass:
            game = _captain_call_or_none(hands[position.index], history)
            if game is not None:
                call = game
                fallback = Fallback.PLACEMENT
        calls.append(_call_record(position, call, selection, fallback, error))
        history.calls.append(call)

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
