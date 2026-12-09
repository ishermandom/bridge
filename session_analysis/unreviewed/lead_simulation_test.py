# Copyright 2026 Ilya Sherman (ishermandom@)
# SPDX-License-Identifier: MIT
"""Tests for judging an opening lead by dealing the hands the leader could not
see.
"""

import datetime
import math
from collections.abc import Mapping
from pathlib import Path

import pytest

from session_analysis.enums import (
  Direction,
  Penalty,
  Rank,
  Side,
  Strain,
  Suit,
  Vulnerability,
)
from session_analysis.models import (
  Board,
  BoardNumber,
  Card,
  Contract,
  Lead,
  Outcome,
  PairIdentity,
  PlayedContract,
  Result,
  Schedule,
  Session,
)
from session_analysis.notation import hand_from_holdings
from session_analysis.testing import provenance
from session_analysis.testing.deals import a_deal_the_lead_decides
from session_analysis.unreviewed.hand_evaluation import high_card_points
from session_analysis.unreviewed.lead_inferences import BoardInferences
from session_analysis.unreviewed.lead_simulation import (
  LeadScore,
  compare,
  deal_hidden_hands,
  main,
  score_leads,
  simulate_leads,
)

_WEST_HAND = hand_from_holdings(['5432', 'AKQJ', '5432', '2'])


def _card(rank: Rank, suit: Suit) -> Card:
  """A card, spelled out where a test names one."""
  return Card(rank=rank, suit=suit)


# --- dealing the hidden hands ---


def test_every_deal_keeps_the_leader_s_hand() -> None:
  dealt = deal_hidden_hands(
    leader=Direction.WEST,
    leader_hand=_WEST_HAND,
    rules={},
    count=5,
    seed=1,
    max_tries=100,
  )

  assert {deal.hands[Direction.WEST] for deal in dealt.deals} == {_WEST_HAND}


def test_every_deal_holds_each_card_once() -> None:
  dealt = deal_hidden_hands(
    leader=Direction.WEST,
    leader_hand=_WEST_HAND,
    rules={},
    count=5,
    seed=1,
    max_tries=100,
  )

  for deal in dealt.deals:
    cards = [card for hand in deal.hands.values() for card in hand.cards]
    assert len(set(cards)) == len(cards) == 52


def test_every_dealt_hand_fits_its_seat_s_rule() -> None:
  dealt = deal_hidden_hands(
    leader=Direction.WEST,
    leader_hand=_WEST_HAND,
    rules={Direction.SOUTH: lambda hand: high_card_points(hand) >= 15},
    count=20,
    seed=1,
    max_tries=100_000,
  )

  assert len(dealt.deals) == 20
  assert all(
    high_card_points(deal.hands[Direction.SOUTH]) >= 15 for deal in dealt.deals
  )


def test_the_same_seed_deals_the_same_deals() -> None:
  def dealt_with(seed: int) -> object:
    return deal_hidden_hands(
      leader=Direction.WEST,
      leader_hand=_WEST_HAND,
      rules={},
      count=3,
      seed=seed,
      max_tries=100,
    ).deals

  assert dealt_with(7) == dealt_with(7)
  assert dealt_with(7) != dealt_with(8)


def test_trying_stops_at_the_limit_rather_than_running_on() -> None:
  # A rule no hand can meet.
  dealt = deal_hidden_hands(
    leader=Direction.WEST,
    leader_hand=_WEST_HAND,
    rules={Direction.NORTH: lambda hand: False},
    count=5,
    seed=1,
    max_tries=50,
  )

  assert dealt.deals == ()
  assert dealt.tries == 50


def test_a_leader_s_hand_short_of_thirteen_cards_is_refused() -> None:
  with pytest.raises(ValueError, match='thirteen'):
    deal_hidden_hands(
      leader=Direction.WEST,
      leader_hand=hand_from_holdings(['5432', 'AKQJ', '5432', '']),
      rules={},
      count=1,
      seed=1,
      max_tries=1,
    )


# --- scoring the leads against one another ---

_ACE_OF_HEARTS = _card(Rank.ACE, Suit.HEARTS)
_KING_OF_HEARTS = _card(Rank.KING, Suit.HEARTS)
_TWO_OF_SPADES = _card(Rank.TWO, Suit.SPADES)


def _score(
  *deals: Mapping[Card, int], tricks_to_defeat: int = 4
) -> list[LeadScore]:
  """Score leads over deals given as the defense's tricks after each card."""
  return list(score_leads(deals, tricks_to_defeat=tricks_to_defeat))


def test_a_lead_earns_a_point_per_card_beaten_and_half_per_card_tied() -> None:
  scores = _score(
    {_ACE_OF_HEARTS: 4, _KING_OF_HEARTS: 4, _TWO_OF_SPADES: 0},
  )

  # Each heart beats the ♠2 and ties the other heart: one and a half of two.
  assert [(score.cards, score.matchpoints) for score in scores] == [
    ((_ACE_OF_HEARTS, _KING_OF_HEARTS), 0.75),
    ((_TWO_OF_SPADES,), 0.0),
  ]


def test_cards_that_differ_on_any_deal_are_separate_leads() -> None:
  scores = _score(
    {_ACE_OF_HEARTS: 4, _KING_OF_HEARTS: 4, _TWO_OF_SPADES: 0},
    {_ACE_OF_HEARTS: 4, _KING_OF_HEARTS: 3, _TWO_OF_SPADES: 0},
  )

  assert [score.cards for score in scores] == [
    (_ACE_OF_HEARTS,),
    (_KING_OF_HEARTS,),
    (_TWO_OF_SPADES,),
  ]


def test_a_lead_s_average_counts_the_defense_s_tricks() -> None:
  scores = _score(
    {_ACE_OF_HEARTS: 4, _TWO_OF_SPADES: 0},
    {_ACE_OF_HEARTS: 2, _TWO_OF_SPADES: 0},
  )

  assert scores[0].average_tricks == 3.0


def test_the_defeat_share_counts_deals_reaching_the_defeating_trick() -> None:
  scores = _score(
    {_ACE_OF_HEARTS: 4, _TWO_OF_SPADES: 0},
    {_ACE_OF_HEARTS: 3, _TWO_OF_SPADES: 0},
    tricks_to_defeat=4,
  )

  assert scores[0].defeat_share == 0.5


# --- comparing two leads ---


def _make_lead_score(*matchpoints_by_deal: float) -> LeadScore:
  """A lead scored as given on each deal; only those scores are compared."""
  return LeadScore(
    cards=(_TWO_OF_SPADES,),
    matchpoints=sum(matchpoints_by_deal) / len(matchpoints_by_deal),
    average_tricks=0.0,
    defeat_share=0.0,
    matchpoints_by_deal=matchpoints_by_deal,
  )


def test_a_comparison_is_the_mean_gap_deal_by_deal() -> None:
  difference = compare(_make_lead_score(1.0, 0.5), _make_lead_score(0.5, 0.5))

  # Gaps of 0.5 and 0: their mean, and the spread of the two over root two.
  assert difference.mean == 0.25
  assert difference.standard_error is not None
  assert math.isclose(difference.standard_error, 0.25)


def test_a_single_deal_has_no_standard_error() -> None:
  difference = compare(_make_lead_score(1.0), _make_lead_score(0.5))

  assert difference.standard_error is None


# --- simulating with the solver ---


def test_the_solver_scores_every_lead_on_every_deal() -> None:
  scores = simulate_leads(
    [a_deal_the_lead_decides()],
    declarer=Direction.SOUTH,
    strain=Strain.NOTRUMP,
    level=4,
  )

  # West's four hearts each cash the defense's four tricks and beat 4NT; any
  # other card gives South all thirteen. A heart beats nine cards and ties
  # three.
  best = scores[0]
  assert {card.suit for card in best.cards} == {Suit.HEARTS}
  assert best.matchpoints == (9 + 3 / 2) / 12
  assert best.defeat_share == 1.0


# --- the command ---

_SESSION_DATE = datetime.date(2026, 6, 29)


def _write_record(directory: Path) -> Path:
  """A record of one board: 4NT by South on `a_deal_the_lead_decides`.

  West led the ♠2, which the deal's own count shows cost the four heart tricks.
  """
  board = Board(
    number=BoardNumber(
      raw='5',
      schedule=Schedule(
        number=5, dealer=Direction.NORTH, vulnerability=Vulnerability.NONE
      ),
    ),
    outcome=Outcome(
      raw='4NS',
      resolution=PlayedContract(
        contract=Contract(
          level=4,
          strain=Strain.NOTRUMP,
          declarer=Direction.SOUTH,
          penalty=Penalty.NONE,
        ),
        result=Result(tricks_taken=13),
      ),
    ),
    opening_lead=Lead(raw='2S', card=_TWO_OF_SPADES),
    our_pair=PairIdentity(number='3', side=Side.EAST_WEST),
    deal=a_deal_the_lead_decides(),
  )
  session = Session(
    event='Monday Pairs',
    date=_SESSION_DATE,
    source=provenance.sheet_source(),
    boards=(board,),
  )
  record = directory / 'pabc-mon-2026-06-29.json'
  record.write_text(session.model_dump_json())
  return record


def _make_inferences(*, leader_hand: str, board: int = 5) -> BoardInferences:
  """Inferences for the recorded board that let every hidden hand through."""
  return BoardInferences(
    date=_SESSION_DATE,
    board=board,
    leader_hand=leader_hand,
    rules={},
  )


def test_the_command_reports_on_a_board_with_kept_inferences(
  tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  record = _write_record(tmp_path)

  status = main(
    [str(record), '5', '--deals', '10'],
    settled=[_make_inferences(leader_hand='5432.AKQJ.5432.2')],
  )

  output = capsys.readouterr().out
  assert status == 0
  assert output.startswith('Board 5: 4NT by S, W on lead')
  assert '(led' in output


def test_the_command_refuses_a_board_with_no_kept_inferences(
  tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  record = _write_record(tmp_path)

  status = main([str(record), '5', '--deals', '10'], settled=[])

  assert status == 1
  assert 'no inferences' in capsys.readouterr().err


def test_the_command_refuses_inferences_kept_for_another_hand(
  tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  record = _write_record(tmp_path)

  status = main(
    [str(record), '5', '--deals', '10'],
    settled=[_make_inferences(leader_hand='AKQJ.5432.5432.2')],
  )

  assert status == 1
  assert 'leader holding' in capsys.readouterr().err
