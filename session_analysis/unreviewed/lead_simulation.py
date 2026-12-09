# Copyright 2026 Ilya Sherman (ishermandom@)
# SPDX-License-Identifier: MIT
"""Whether an opening lead was a good choice, judged from the leader's chair.

A double-dummy count says how one lead fared against the deal as it lay. The
leader saw only their own hand and the auction, so a fair verdict deals the
three hidden hands many times over, keeping only the deals the auction allows by
the rules `lead_inferences` keeps for the board, and asks how each card the
leader could have led fares across them all.

Leads are scored for matchpoints, against one another. On each deal, a lead
earns a point for every other card in the leader's hand it beats, by taking more
tricks for the defense, and half a point for every card it ties; its score is
the average over the deals, as a share of the most a lead could earn. A trick
counts alike whether or not it beats the contract, as at matchpoints it does.
Cards that fare the same on every deal — the ♠8 and ♠9 of ♠98763, say — are
reported together, as one lead.

Run as a command against a session record:

```text
python -m session_analysis.unreviewed.lead_simulation RECORD BOARD
```

The report ranks the leads, marks the one made and any the double dummy found
safe on the actual deal, and sets the lead made against the best.
"""

import argparse
import dataclasses
import random
import statistics
import sys
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path

from session_analysis import notation
from session_analysis.enums import Direction, Penalty, Rank, Strain, Suit
from session_analysis.models import (
  Board,
  Card,
  Contract,
  Deal,
  Hand,
  PlayedContract,
  Session,
)
from session_analysis.unreviewed import (
  deal_checks,
  double_dummy_solving,
  lead_inferences,
)
from session_analysis.unreviewed.lead_spelling import spell_card

_DECK: Sequence[Card] = tuple(
  Card(rank=rank, suit=suit) for suit in Suit for rank in Rank
)

# Where a card sorts when the cards of one lead are listed: spades first, and
# high cards first within a suit.
_CARD_ORDER: Mapping[Card, int] = {
  Card(rank=rank, suit=suit): order
  for order, (suit, rank) in enumerate(
    (suit, rank)
    for suit in notation.SUITS_HIGH_TO_LOW
    for rank in reversed(Rank)
  )
}

_PENALTY_MARKS: Mapping[Penalty, str] = {
  Penalty.NONE: '',
  Penalty.DOUBLED: 'x',
  Penalty.REDOUBLED: 'xx',
}


class SimulationError(Exception):
  """A board that cannot be simulated, as recorded or as asked for."""


@dataclasses.dataclass(frozen=True)
class DealtHands:
  """The deals found that the auction allows, and the tries it took."""

  deals: tuple[Deal, ...]
  tries: int


@dataclasses.dataclass(frozen=True)
class LeadScore:
  """How one lead fared across the deals: one card, or several that fared alike.

  For example, `cards=(♥A, ♥K)` with `matchpoints=0.75` is two hearts that took
  the same tricks on every deal, and between them beat or tied the leader's
  other cards for three quarters of the matchpoints a lead could earn.
  """

  cards: tuple[Card, ...]
  # A share of the most a lead could earn, from 0 to 1.
  matchpoints: float
  # The defense's tricks, on average over the deals.
  average_tricks: float
  # The share of the deals on which the defense beat the contract.
  defeat_share: float
  # The matchpoints on each deal, in the deals' order, so that two leads can be
  # compared deal by deal.
  matchpoints_by_deal: tuple[float, ...]


@dataclasses.dataclass(frozen=True)
class PairedDifference:
  """How far one lead's matchpoints ran ahead of another's, deal by deal.

  For example, `mean=-0.036` with `standard_error=0.006` is a lead 3.6 points
  behind the other, a gap six times its own uncertainty.
  """

  mean: float
  # None with fewer than two deals, where a spread cannot be measured.
  standard_error: float | None


def deal_hidden_hands(
  *,
  leader: Direction,
  leader_hand: Hand,
  rules: Mapping[Direction, lead_inferences.HandRule],
  count: int,
  seed: int,
  max_tries: int,
) -> DealtHands:
  """Deals keeping the leader's hand, each hidden hand fitting its seat's rule.

  For example, with a rule that South holds 14 to 17 balanced, every deal
  returned gives South such a hand and the leader the hand given. Each try
  shuffles the 39 cards the leader does not hold and deals thirteen to each
  other seat, keeping the try if every hand fits its rule; a seat without a rule
  takes whatever it is dealt. Trying stops at `count` deals kept or `max_tries`
  made, so rules tighter than expected return fewer deals rather than running
  without end. The shuffle is seeded, so the same arguments deal the same deals.

  Raises:
    ValueError: the leader's hand is not thirteen distinct cards.
  """
  held = set(leader_hand.cards)
  if len(held) != 13 or len(leader_hand.cards) != 13:
    raise ValueError(
      f"the leader's hand must be thirteen distinct cards, not "
      f'{notation.written_hand(leader_hand)!r}'
    )
  hidden = [card for card in _DECK if card not in held]
  seats = [seat for seat in notation.SEATS_CLOCKWISE if seat is not leader]
  shuffler = random.Random(seed)

  deals: list[Deal] = []
  tries = 0
  while len(deals) < count and tries < max_tries:
    tries += 1
    shuffler.shuffle(hidden)
    hands: dict[Direction, Hand] = {}
    for index, seat in enumerate(seats):
      hand = Hand(cards=tuple(hidden[13 * index : 13 * (index + 1)]))
      rule = rules.get(seat)
      # A hand that breaks its rule ends the try without dealing the rest.
      if rule and not rule(hand):
        break
      hands[seat] = hand
    else:
      deals.append(Deal(hands={leader: leader_hand, **hands}))
  return DealtHands(deals=tuple(deals), tries=tries)


def simulate_leads(
  deals: Sequence[Deal], *, declarer: Direction, strain: Strain, level: int
) -> Sequence[LeadScore]:
  """Every lead's score across the deals, best first.

  For example, against 4NT by South on a deal where only West's four top hearts
  cash, the hearts come first: each beats West's nine other cards and ties the
  other three hearts on that deal.
  """
  declarer_tricks = double_dummy_solving.tricks_after_each_lead_in_deals(
    deals, declarer=declarer, strain=strain
  )
  defense_tricks = [
    {card: 13 - tricks for card, tricks in by_card.items()}
    for by_card in declarer_tricks
  ]
  # Declarer needs six tricks more than the level, so the defense beats the
  # contract with one more than the rest.
  return score_leads(
    defense_tricks, tricks_to_defeat=13 - (notation.BOOK + level) + 1
  )


def score_leads(
  defense_tricks_by_deal: Sequence[Mapping[Card, int]],
  *,
  tricks_to_defeat: int,
) -> Sequence[LeadScore]:
  """Each lead's matchpoints against the leader's other cards, best first.

  For example, over one deal on which ♥A and ♥K each take four tricks for the
  defense and ♠2 takes none, the two hearts are one lead scoring 0.75 — each
  beats the ♠2 and ties the other heart, one and a half points of two — and the
  ♠2 scores nothing.

  Every deal must offer the same cards, the leader's whole hand.
  """
  cards = sorted(defense_tricks_by_deal[0], key=_CARD_ORDER.__getitem__)
  others = len(cards) - 1
  matchpoints: dict[Card, list[float]] = {card: [] for card in cards}
  for by_card in defense_tricks_by_deal:
    for card in cards:
      taken = by_card[card]
      beaten = sum(other < taken for other in by_card.values())
      # The card ties itself, which is no tie at all.
      tied = sum(other == taken for other in by_card.values()) - 1
      matchpoints[card].append((beaten + tied / 2) / others)

  # Cards that took the same tricks on every deal are one lead.
  groups: dict[tuple[int, ...], list[Card]] = {}
  for card in cards:
    taken_by_deal = tuple(by_card[card] for by_card in defense_tricks_by_deal)
    groups.setdefault(taken_by_deal, []).append(card)

  scores = [
    LeadScore(
      cards=tuple(group),
      matchpoints=statistics.fmean(matchpoints[group[0]]),
      average_tricks=statistics.fmean(taken_by_deal),
      defeat_share=sum(taken >= tricks_to_defeat for taken in taken_by_deal)
      / len(taken_by_deal),
      matchpoints_by_deal=tuple(matchpoints[group[0]]),
    )
    for taken_by_deal, group in groups.items()
  ]
  return sorted(scores, key=lambda score: -score.matchpoints)


def compare(first: LeadScore, second: LeadScore) -> PairedDifference:
  """How far `first` ran ahead of `second`, deal by deal, with its uncertainty.

  Both leads were scored on the same deals, so their difference on each deal
  cancels out the luck of the deal; the standard error of that difference is
  what says whether a gap is real.
  """
  differences = [
    ahead - behind
    for ahead, behind in zip(
      first.matchpoints_by_deal, second.matchpoints_by_deal, strict=True
    )
  ]
  error = (
    statistics.stdev(differences) / len(differences) ** 0.5
    if len(differences) >= 2
    else None
  )
  return PairedDifference(
    mean=statistics.fmean(differences), standard_error=error
  )


@dataclasses.dataclass(frozen=True)
class _BoardToSimulate:
  """What a simulation needs from one board of a record."""

  number: int
  contract: Contract
  deal: Deal
  leader: Direction
  lead_made: Card | None


def _board_to_simulate(session: Session, number: int) -> _BoardToSimulate:
  """The board numbered `number`, with what a simulation needs from it.

  Raises:
    SimulationError: the session has no such board, or the board records no
      played contract or no well-formed deal.
  """
  board: Board | None = next(
    (
      board
      for board in session.boards
      if board.number.schedule and board.number.schedule.number == number
    ),
    None,
  )
  if not board:
    raise SimulationError(f'no board {number} in the session')
  resolution = board.outcome.resolution if board.outcome else None
  if not isinstance(resolution, PlayedContract):
    raise SimulationError(f'board {number} records no played contract')
  if not board.deal:
    raise SimulationError(f'board {number} carries no deal')
  issues = deal_checks.find_deal_issues(board.deal)
  if issues:
    raise SimulationError(
      f'board {number} has a malformed deal: '
      f'{"; ".join(issue.message for issue in issues)}'
    )
  contract = resolution.contract
  return _BoardToSimulate(
    number=number,
    contract=contract,
    deal=board.deal,
    leader=contract.declarer.left_hand_opponent,
    lead_made=board.opening_lead.card if board.opening_lead else None,
  )


def _report(
  board: _BoardToSimulate,
  inferences: lead_inferences.BoardInferences,
  dealt: DealtHands,
  scores: Sequence[LeadScore],
) -> Iterator[str]:
  """The simulation's findings, a line at a time."""
  contract = board.contract
  spelled_contract = (
    f'{contract.level}{contract.strain.value}'
    f'{_PENALTY_MARKS[contract.penalty]} by {contract.declarer}'
  )
  leader_hand = board.deal.hands[board.leader]
  yield (
    f'Board {board.number}: {spelled_contract}, {board.leader} on lead '
    f'holding {notation.written_hand(leader_hand)}'
  )
  yield (
    f'{len(dealt.deals)} deals the auction allows, found in {dealt.tries:,} '
    f'tries.'
  )
  outside = [
    seat
    for seat, rule in inferences.rules.items()
    if not rule(board.deal.hands[seat])
  ]
  if outside:
    seats = ', '.join(seat.value for seat in outside)
    yield f'The actual deal breaks the rule for {seats}.'
  else:
    yield 'The actual deal fits every rule.'
  yield ''

  safe = _safe_on_the_actual_deal(board)
  labels = [_lead_label(score, board.lead_made, safe) for score in scores]
  width = max(len(label) for label in labels)
  yield f'{"lead":<{width}}  matchpoints  defense tricks  beats contract'
  for label, score in zip(labels, scores, strict=True):
    yield (
      f'{label:<{width}}  {score.matchpoints:>11.0%}  '
      f'{score.average_tricks:>14.2f}  {score.defeat_share:>14.0%}'
    )

  made = next(
    (score for score in scores if board.lead_made in score.cards), None
  )
  if not made:
    return
  yield ''
  best = scores[0]
  if made is best:
    yield 'The lead made scored best.'
    return
  difference = compare(made, best)
  uncertainty = (
    f' (± {difference.standard_error * 100:.1f})'
    if difference.standard_error is not None
    else ''
  )
  yield (
    f'The lead made against the best, {_spell_cards(best.cards)}: '
    f'{difference.mean * 100:+.1f} points{uncertainty}.'
  )


def _safe_on_the_actual_deal(board: _BoardToSimulate) -> frozenset[Card]:
  """The leads that held declarer to fewest tricks on the deal as it lay."""
  tricks = double_dummy_solving.tricks_after_each_lead(
    board.deal,
    declarer=board.contract.declarer,
    strain=board.contract.strain,
  )
  fewest = min(tricks.values())
  return frozenset(card for card, count in tricks.items() if count == fewest)


def _lead_label(
  score: LeadScore, lead_made: Card | None, safe: frozenset[Card]
) -> str:
  """A lead's cards, marked where it was the lead made or a safe one."""
  marks = []
  if lead_made in score.cards:
    marks.append('led')
  if set(score.cards) <= safe:
    marks.append('safe')
  spelled = _spell_cards(score.cards)
  return f'{spelled} ({", ".join(marks)})' if marks else spelled


def _spell_cards(cards: Sequence[Card]) -> str:
  """Cards as the transcript writes leads, a space between two."""
  return ' '.join(spell_card(card) for card in cards)


def _simulate_board(
  record: Path,
  number: int,
  *,
  settled: Sequence[lead_inferences.BoardInferences],
  count: int,
  seed: int,
  max_tries: int,
) -> Iterator[str]:
  """Simulate one board of a record, and report on it.

  Raises:
    SimulationError: the record cannot be read, the board cannot be
      simulated, or no inferences are kept for it.
  """
  try:
    session = Session.model_validate_json(record.read_text())
  except (OSError, ValueError) as error:
    raise SimulationError(f'cannot read a session: {error}') from error
  board = _board_to_simulate(session, number)

  inferences = (
    lead_inferences.find_inferences(settled, session.date, number)
    if session.date
    else None
  )
  if not inferences:
    raise SimulationError(
      f'no inferences are kept for board {number} of {session.date}; settle '
      f'them and add them to lead_inferences'
    )
  leader_hand = board.deal.hands[board.leader]
  written = notation.written_hand(leader_hand)
  if written != inferences.leader_hand:
    raise SimulationError(
      f'the inferences kept for board {number} of {session.date} are for a '
      f'leader holding {inferences.leader_hand}, not {written}'
    )

  dealt = deal_hidden_hands(
    leader=board.leader,
    leader_hand=leader_hand,
    rules=inferences.rules,
    count=count,
    seed=seed,
    max_tries=max_tries,
  )
  if not dealt.deals:
    raise SimulationError(
      f'no deal fit the inferences for board {number} in {dealt.tries:,} tries'
    )
  scores = simulate_leads(
    dealt.deals,
    declarer=board.contract.declarer,
    strain=board.contract.strain,
    level=board.contract.level,
  )
  return _report(board, inferences, dealt, scores)


def main(
  argv: Sequence[str] | None = None,
  *,
  settled: Sequence[lead_inferences.BoardInferences] = lead_inferences.SETTLED,
) -> int:
  """Simulate the opening lead on one board of a session record.

  Args:
    argv: the command line, without the program's name; `sys.argv`'s when None.
    settled: the inferences to look the board up in; injectable so tests can
      supply their own.

  Returns:
    The exit status: non-zero if the board could not be simulated.
  """
  arguments = _parse_args(argv)
  try:
    lines = list(
      _simulate_board(
        arguments.record,
        arguments.board,
        settled=settled,
        count=arguments.deals,
        seed=arguments.seed,
        max_tries=arguments.max_tries,
      )
    )
  except SimulationError as error:
    print(f'{arguments.record}: {error}', file=sys.stderr)
    return 1
  for line in lines:
    print(line)
  return 0


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
  """Parse the command line: which board to simulate, and how many deals."""
  parser = argparse.ArgumentParser(
    description='Judge the opening lead on one board by dealing the hands '
    'the leader could not see, as the auction allows them.'
  )
  parser.add_argument('record', type=Path, help='the session record')
  parser.add_argument('board', type=int, help='the board number')
  parser.add_argument(
    '--deals', type=int, default=2000, help='how many deals to keep'
  )
  parser.add_argument(
    '--seed',
    type=int,
    default=0,
    help='seeds the shuffle; the same seed deals the same deals',
  )
  parser.add_argument(
    '--max-tries',
    type=int,
    default=5_000_000,
    help='how many shuffles to try before settling for fewer deals',
  )
  return parser.parse_args(argv)


if __name__ == '__main__':
  sys.exit(main())
