# Copyright 2026 Ilya Sherman (ishermandom@)
# SPDX-License-Identifier: MIT
"""Compare the site's bidder with EPBot on random deals, scored double dummy.

The site's robots bid with the vendored SAYC Bridge bidder. This harness bids
the same random deals with it and with EPBot, the rule-based engine inside
Edward Piwowar's BBA, playing its SAYC card for both sides, then scores both
contracts at their double-dummy trick counts. EPBot is a strong, mature bidder,
so the deals where the two differ most are where the site's bidder most needs
work.

Neither EPBot nor the native solver ships in this repository. EPBot lives
outside it (its library carries no license); the solver builds with
`dds/build.sh native`.

Usage, from the repository root:

```sh
uv run --no-project python practice/declaring/scratch/tools/compare_bidders.py \\
  --deals 500 --seed 1 --output /tmp/bidder-comparison
```

It prints a summary and writes `deals.jsonl`, one record per deal, and
`worst.txt`, the deals the site's bidder loses most IMPs on, with both auctions.
"""

import argparse
import collections
import ctypes
import dataclasses
import importlib
import json
import logging
import pathlib
import random
import statistics
import sys
from collections.abc import Callable, Mapping, Sequence

SCRATCH_DIRECTORY = pathlib.Path(__file__).resolve().parent.parent
BIDDER_SOURCE = SCRATCH_DIRECTORY / 'third_party' / 'saycbridge' / 'src'
DEFAULT_DDS_LIBRARY = SCRATCH_DIRECTORY / 'dds' / '.cache' / 'libdds.dylib'
DEFAULT_EPBOT_HOME = pathlib.Path('/Users/Shared/data/bridge/epbot')
EPBOT_CARD = 'BBA-Sayc.bbsa'

SEATS = 'NESW'
RANKS = 'AKQJT98765432'
# Strains in the solver's table order, which is also the order of its suits.
SOLVER_STRAINS = 'SHDCN'
GAME_LEVEL = {'C': 5, 'D': 5, 'H': 4, 'S': 4, 'N': 3}
VULNERABILITY_CYCLE = (
  'None', 'NS', 'EW', 'Both', 'NS', 'EW', 'Both', 'None',
  'EW', 'Both', 'None', 'NS', 'Both', 'None', 'NS', 'EW',
)  # fmt: skip
PASS = 'P'
NON_BIDS = ('P', 'X', 'XX')
# How `worst.txt` marks a call that didn't come from one of the bidder's rules:
# a pass for want of a rule, the captain's game, and partner passing it.
FALLBACK_MARKERS = {
  'no_rule': '!',
  'placement': '*',
  'partner_placed': '=',
}
# The upper bounds of each IMP band: a difference up to 10 is 0 IMPs, and so on;
# anything past the last bound is 24.
IMP_BOUNDS = (
  10, 40, 80, 120, 160, 210, 260, 310, 360, 420, 490, 590,
  740, 890, 1090, 1290, 1490, 1740, 1990, 2240, 2490, 2990, 3490, 3990,
)  # fmt: skip


class HarnessError(Exception):
  """A bidder or the solver failed, or answered something unusable."""


@dataclasses.dataclass(frozen=True)
class Board:
  """One random deal and its conditions. Hands are PBN, spades first."""

  number: int
  dealer: str
  vulnerability: str
  hands: tuple[tuple[str, str], ...]

  def hand(self, seat: str) -> str:
    """The PBN text of `seat`'s hand."""
    return dict(self.hands)[seat]


@dataclasses.dataclass(frozen=True)
class Contract:
  """A final contract: `strain` is one of `CDHSN`, `doubling` '', X, or XX."""

  level: int
  strain: str
  declarer: str
  doubling: str


# --- Dealing and auctions ---


def random_board(number: int, random_source: random.Random) -> Board:
  """A uniformly random deal with a random dealer."""
  deck = [(suit, rank) for suit in range(4) for rank in RANKS]
  random_source.shuffle(deck)
  hands = []
  for seat_index, seat in enumerate(SEATS):
    cards = set(deck[seat_index * 13 : seat_index * 13 + 13])
    holdings = (
      ''.join(rank for rank in RANKS if (suit, rank) in cards)
      for suit in range(4)
    )
    hands.append((seat, '.'.join(holdings)))
  return Board(
    number=number,
    dealer=random_source.choice(SEATS),
    vulnerability=VULNERABILITY_CYCLE[(number - 1) % 16],
    hands=tuple(hands),
  )


def partner_of(seat: str) -> str:
  """The seat across the table."""
  return SEATS[(SEATS.index(seat) + 2) % 4]


def left_of(seat: str) -> str:
  """The next seat clockwise."""
  return SEATS[(SEATS.index(seat) + 1) % 4]


def is_auction_over(calls: Sequence[str]) -> bool:
  """Whether `calls` ends the auction: four passes, or three after a call."""
  if len(calls) == 4 and all(call == PASS for call in calls):
    return True
  has_bid = any(call not in NON_BIDS for call in calls)
  return has_bid and len(calls) >= 4 and all(c == PASS for c in calls[-3:])


def final_contract(dealer: str, calls: Sequence[str]) -> Contract | None:
  """The contract `calls` ends in, or None when passed out."""
  seats = [SEATS[(SEATS.index(dealer) + i) % 4] for i in range(len(calls))]
  bid_indexes = [i for i, call in enumerate(calls) if call not in NON_BIDS]
  if not bid_indexes:
    return None
  last = bid_indexes[-1]
  level, strain = int(calls[last][0]), calls[last][1]
  side = (seats[last], partner_of(seats[last]))
  declarer = next(
    seats[i] for i in bid_indexes if seats[i] in side and calls[i][1] == strain
  )
  doubling = ''
  for call in calls[last + 1 :]:
    if call in ('X', 'XX'):
      doubling = call
  return Contract(level, strain, declarer, doubling)


def load_site_bidder(source: pathlib.Path) -> Callable[[str], str]:
  """The vendored bidder's JSON entry point, `browser_entry.bid_deal`."""
  sys.path.insert(0, str(source))
  # The bidder logs a warning for each position its rules don't cover.
  logging.disable(logging.WARNING)
  module = importlib.import_module('browser_entry')
  bid_deal = module.bid_deal
  if not callable(bid_deal):
    raise HarnessError('browser_entry.bid_deal is not callable')

  def bid(request: str) -> str:
    reply = bid_deal(request)
    if not isinstance(reply, str):
      raise HarnessError(f'bid_deal returned {type(reply)} for {request}')
    return reply

  return bid


@dataclasses.dataclass(frozen=True)
class SiteAuction:
  """The site's bidder's calls, and the same calls marked for reading.

  In `marked`, a call the bidder made by default, for want of a rule, ends in
  `!`; a call the placement layer made in place of such a default ends in `*`.
  """

  calls: tuple[str, ...]
  marked: tuple[str, ...]
  # The bidder's rule for each call, or '' where no rule chose it.
  rules: tuple[str, ...]


def site_auction(bid: Callable[[str], str], board: Board) -> SiteAuction:
  """The site's bidder's calls for `board`, dealer first."""
  request = {
    'dealer': board.dealer,
    'vulnerability': board.vulnerability,
    'hands': dict(board.hands),
  }
  reply = json.loads(bid(json.dumps(request)))
  if not isinstance(reply, dict) or not isinstance(reply.get('calls'), list):
    raise HarnessError(f'Unexpected reply for board {board.number}: {reply}')
  calls = []
  marked = []
  rules = []
  for entry in reply['calls']:
    call = entry.get('call') if isinstance(entry, dict) else None
    if not isinstance(call, str):
      raise HarnessError(f'Malformed call {entry} on board {board.number}')
    calls.append(call)
    fallback = entry.get('fallback')
    marked.append(call + FALLBACK_MARKERS.get(str(fallback), ''))
    rules.append(str(entry.get('rule') or ''))
  return SiteAuction(tuple(calls), tuple(marked), tuple(rules))


# --- EPBot ---

# EPBot numbers vulnerability this way, and calls 0-2 as pass, double and
# redouble, then the 35 bids from 1C up starting at code 5.
EPBOT_VULNERABILITY = {'None': 0, 'EW': 1, 'NS': 2, 'Both': 3}
EPBOT_STRAINS = 'CDHSN'
EPBOT_FIRST_BID_CODE = 5
EPBOT_MATCHPOINTS = 0
MOST_CALLS = 100


@dataclasses.dataclass(frozen=True)
class ConventionCard:
  """A BBA card file: a base system plus on-off convention switches."""

  system_type: int
  switches: tuple[tuple[str, bool], ...]

  @classmethod
  def read(cls, path: pathlib.Path) -> ConventionCard:
    """Parses `name = 0|1` lines, one of them naming the base system."""
    system_type = None
    switches = []
    for line in path.read_text().splitlines():
      name, separator, value = line.partition(' = ')
      if not separator:
        continue
      if name == 'System type':
        system_type = int(value)
      else:
        switches.append((name, value.strip() == '1'))
    if system_type is None:
      raise HarnessError(f'{path} names no "System type"')
    return cls(system_type=system_type, switches=tuple(switches))


def load_epbot(library_path: pathlib.Path) -> ctypes.CDLL:
  """Loads EPBot's native library and declares the entry points used here.

  The signatures follow the bidding-analysis harness in
  `session_analysis/scratch/robot_auctions.py`, which worked them out first.
  """
  library = ctypes.CDLL(str(library_path))
  pointer = ctypes.c_void_p
  integer = ctypes.c_int
  text = ctypes.c_char_p
  signatures: Mapping[str, tuple[object, Sequence[object]]] = {
    'epbot_create': (pointer, ()),
    'epbot_destroy': (None, (pointer,)),
    'epbot_get_last_error': (text, ()),
    'epbot_new_hand': (
      integer,
      (pointer, integer, text, integer, integer, integer, integer),
    ),
    'epbot_set_system_type': (integer, (pointer, integer, integer)),
    'epbot_set_conventions': (integer, (pointer, integer, text, integer)),
    'epbot_set_scoring': (integer, (pointer, integer)),
    'epbot_set_bid': (integer, (pointer, integer, integer, text)),
    'epbot_get_bid': (integer, (pointer,)),
  }
  for name, (result_type, argument_types) in signatures.items():
    function = getattr(library, name)
    function.restype = result_type
    function.argtypes = argument_types
  return library


def epbot_hand(pbn_hand: str) -> str:
  """A hand the way EPBot takes it: clubs first, one suit per line."""
  return '\n'.join(reversed(pbn_hand.split('.')))


def epbot_call(code: int) -> str:
  """An EPBot call code in this harness's notation: `P`, `X`, `XX`, `1C`."""
  if 0 <= code < len(NON_BIDS):
    return NON_BIDS[code]
  bid_index = code - EPBOT_FIRST_BID_CODE
  if not 0 <= bid_index < 35:
    raise HarnessError(f'EPBot returned unknown call code {code}')
  return f'{bid_index // 5 + 1}{EPBOT_STRAINS[bid_index % 5]}'


def epbot_code(call: str) -> int:
  """This harness's notation for a call as an EPBot call code."""
  if call in NON_BIDS:
    return NON_BIDS.index(call)
  level, strain = int(call[0]), call[1]
  return EPBOT_FIRST_BID_CODE + (level - 1) * 5 + EPBOT_STRAINS.index(strain)


def epbot_auction(
  library: ctypes.CDLL, card: ConventionCard, board: Board
) -> list[str]:
  """Four EPBot players bid `board`, both sides on `card`."""
  players = []
  try:
    for seat in SEATS:
      handle = library.epbot_create()
      if not handle:
        raise HarnessError('epbot_create failed')
      player = ctypes.c_void_p(handle)
      players.append(player)
      status = library.epbot_new_hand(
        player,
        SEATS.index(seat),
        epbot_hand(board.hand(seat)).encode(),
        SEATS.index(board.dealer),
        EPBOT_VULNERABILITY[board.vulnerability],
        0,
        0,
      )
      if status < 0:
        raise HarnessError(f'epbot_new_hand failed on board {board.number}')
      library.epbot_set_scoring(player, EPBOT_MATCHPOINTS)
      for side in (0, 1):
        library.epbot_set_system_type(player, side, card.system_type)
        for name, is_on in card.switches:
          library.epbot_set_conventions(player, side, name.encode(), int(is_on))

    calls: list[str] = []
    seat = board.dealer
    while not is_auction_over(calls):
      if len(calls) >= MOST_CALLS:
        raise HarnessError(f'EPBot ran past {MOST_CALLS} calls')
      code = library.epbot_get_bid(players[SEATS.index(seat)])
      if not isinstance(code, int) or code < 0:
        raise HarnessError(f'epbot_get_bid failed on board {board.number}')
      for player in players:
        library.epbot_set_bid(player, SEATS.index(seat), code, b'')
      calls.append(epbot_call(code))
      seat = left_of(seat)
    return calls
  finally:
    for player in players:
      library.epbot_destroy(player)


# --- Double-dummy solving ---


class DdTableDeal(ctypes.Structure):
  """The solver's `DdTableDeal`: holdings as rank bitmasks, [seat][suit]."""

  _fields_ = (('cards', (ctypes.c_uint * 4) * 4),)


class DdTableResults(ctypes.Structure):
  """The solver's `DdTableResults`: tricks as [strain][declarer]."""

  _fields_ = (('res_table', (ctypes.c_int * 4) * 5),)


class ParResults(ctypes.Structure):
  """The solver's `ParResults`: text such as `NS 420`, per bidding side."""

  _fields_ = (
    ('par_score', (ctypes.c_char * 16) * 2),
    ('par_contracts_string', (ctypes.c_char * 128) * 2),
  )


# The solver numbers vulnerability this way for par.
DDS_VULNERABILITY = {'None': 0, 'Both': 1, 'NS': 2, 'EW': 3}


@dataclasses.dataclass(frozen=True)
class Solution:
  """A deal's double-dummy table, `table[seat][strain]`, and its par score.

  Par is the score both sides reach with perfect bidding against each other,
  sacrifices included, from North-South's side.
  """

  table: Mapping[str, Mapping[str, int]]
  north_south_par: int


class DoubleDummySolver:
  """The native double-dummy solver, one context, through its C interface."""

  def __init__(self, library_path: pathlib.Path) -> None:
    self._library = ctypes.CDLL(str(library_path))
    self._library.dds_c_create_solvercontext.restype = ctypes.c_void_p
    self._library.dds_c_create_solvercontext.argtypes = (
      ctypes.c_int,
      ctypes.c_int,
      ctypes.c_int,
    )
    self._library.dds_c_calc_par.restype = ctypes.c_int
    self._library.dds_c_calc_par.argtypes = (
      ctypes.c_void_p,
      ctypes.POINTER(DdTableDeal),
      ctypes.c_int,
      ctypes.POINTER(DdTableResults),
      ctypes.POINTER(ParResults),
    )
    # A large transposition table: kind 1, 64 MB to start, 256 MB at most.
    context = self._library.dds_c_create_solvercontext(1, 64, 256)
    if not context:
      raise HarnessError('The solver failed to create a context')
    self._context = ctypes.c_void_p(context)

  def solve(self, board: Board) -> Solution:
    """The double-dummy table and par for `board`."""
    deal = DdTableDeal()
    for seat_index, seat in enumerate(SEATS):
      for suit_index, holding in enumerate(board.hand(seat).split('.')):
        bits = 0
        for rank in holding:
          bits |= 1 << (14 - RANKS.index(rank))
        deal.cards[seat_index][suit_index] = bits
    results = DdTableResults()
    par = ParResults()
    status = self._library.dds_c_calc_par(
      self._context,
      ctypes.byref(deal),
      DDS_VULNERABILITY[board.vulnerability],
      ctypes.byref(results),
      ctypes.byref(par),
    )
    if status != 1:
      raise HarnessError(f'Solver failed ({status}) on board {board.number}')
    table = {
      seat: {
        strain: results.res_table[strain_index][seat_index]
        for strain_index, strain in enumerate(SOLVER_STRAINS)
      }
      for seat_index, seat in enumerate(SEATS)
    }
    # Par can depend on which side bids first; read the dealer's side's view.
    view = 0 if board.dealer in 'NS' else 1
    par_text = par.par_score[view].value.decode()
    side, _, score_text = par_text.partition(' ')
    score = int(score_text)
    north_south_par = score if side == 'NS' else -score
    return Solution(table, north_south_par)


# --- Scoring ---


def is_vulnerable(vulnerability: str, seat: str) -> bool:
  """Whether `seat`'s side is vulnerable."""
  side = 'NS' if seat in 'NS' else 'EW'
  return vulnerability in ('Both', side)


def duplicate_score(contract: Contract, tricks: int, vulnerable: bool) -> int:
  """Declarer's duplicate score for taking `tricks` in `contract`."""
  needed = contract.level + 6
  multiplier = {'': 1, 'X': 2, 'XX': 4}[contract.doubling]
  if tricks < needed:
    undertricks = needed - tricks
    if not contract.doubling:
      return -undertricks * (100 if vulnerable else 50)
    steps = (200, 300, 300) if vulnerable else (100, 200, 200)
    penalty = sum(steps[i] if i < 3 else 300 for i in range(undertricks))
    return -penalty * (2 if contract.doubling == 'XX' else 1)
  trick_value = 20 if contract.strain in 'CD' else 30
  notrump_bonus = 10 if contract.strain == 'N' else 0
  contract_points = (contract.level * trick_value + notrump_bonus) * multiplier
  game_bonus = 500 if vulnerable else 300
  bonus = game_bonus if contract_points >= 100 else 50
  if contract.level == 7:
    bonus += 1500 if vulnerable else 1000
  elif contract.level == 6:
    bonus += 750 if vulnerable else 500
  bonus += {'': 0, 'X': 50, 'XX': 100}[contract.doubling]
  overtricks = tricks - needed
  if contract.doubling:
    overtrick_value = (200 if vulnerable else 100) * multiplier // 2
  else:
    overtrick_value = trick_value
  return contract_points + bonus + overtricks * overtrick_value


def imps(difference: int) -> int:
  """The IMPs for a score difference, signed like the difference."""
  magnitude = next(
    (i for i, bound in enumerate(IMP_BOUNDS) if abs(difference) <= bound),
    len(IMP_BOUNDS),
  )
  return magnitude if difference >= 0 else -magnitude


@dataclasses.dataclass(frozen=True)
class Result:
  """One bidder's outcome on one board."""

  calls: tuple[str, ...]
  contract: Contract | None
  tricks: int | None
  north_south_score: int


def score_auction(
  board: Board,
  calls: Sequence[str],
  table: Mapping[str, Mapping[str, int]],
  shown_calls: Sequence[str] | None = None,
) -> Result:
  """Scores `calls` at double-dummy tricks, from North-South's side.

  The result shows `shown_calls` in place of `calls` when given, as for the
  site's bidder, whose calls are marked to show how each was chosen.
  """
  shown = tuple(shown_calls if shown_calls is not None else calls)
  contract = final_contract(board.dealer, calls)
  if contract is None:
    return Result(shown, None, None, 0)
  tricks = table[contract.declarer][contract.strain]
  vulnerable = is_vulnerable(board.vulnerability, contract.declarer)
  score = duplicate_score(contract, tricks, vulnerable)
  north_south_score = score if contract.declarer in 'NS' else -score
  return Result(shown, contract, tricks, north_south_score)


# --- Reporting ---


def best_game_strains(
  table: Mapping[str, Mapping[str, int]], declarer: str
) -> list[str]:
  """Strains in which declarer's side makes game double dummy."""
  side = (declarer, partner_of(declarer))
  return [
    strain
    for strain, level in GAME_LEVEL.items()
    if max(table[seat][strain] for seat in side) >= level + 6
  ]


def describe(result: Result) -> str:
  """A result as `4S by N, 10 tricks` or `passed out`."""
  if result.contract is None:
    return 'passed out'
  contract = result.contract
  return (
    f'{contract.level}{contract.strain}{contract.doubling} by '
    f'{contract.declarer}, {result.tricks} tricks'
  )


def summarize(name: str, results: Sequence[tuple[Board, Result]]) -> list[str]:
  """Summary lines for one bidder's results: makes, misses, overbids."""
  counts: collections.Counter[str] = collections.Counter()
  for _, result in results:
    contract = result.contract
    if contract is None or result.tricks is None:
      counts['passed out'] += 1
      continue
    counts['contracts'] += 1
    margin = result.tricks - contract.level - 6
    if margin >= 0:
      counts['makes'] += 1
    elif margin == -1:
      counts['down one'] += 1
    else:
      counts['down two or more'] += 1
    if contract.level >= 6:
      counts['slams'] += 1
    elif contract.level >= GAME_LEVEL[contract.strain]:
      counts['games'] += 1
      counts['games made'] += margin >= 0
    else:
      counts['partscores'] += 1
  contracts = counts['contracts'] or 1
  games = counts['games'] or 1
  return [
    f'{name}: {counts["contracts"]} contracts, '
    f'{counts["passed out"]} passed out',
    f'  makes {100 * counts["makes"] / contracts:.1f}%, '
    f'down one {100 * counts["down one"] / contracts:.1f}%, '
    f'down two or more {100 * counts["down two or more"] / contracts:.1f}%',
    f'  partscores {counts["partscores"]}, games {counts["games"]} '
    f'(made {100 * counts["games made"] / games:.1f}%), '
    f'slams {counts["slams"]}',
  ]


def classify_loss(
  ours: Result, theirs: Result, table: Mapping[str, Mapping[str, int]]
) -> str:
  """A short label for why the site's bidder did worse on a board."""
  if ours.contract is None or theirs.contract is None:
    return 'one side passed out'
  our_side = ours.contract.declarer in 'NS'
  their_side = theirs.contract.declarer in 'NS'
  if our_side != their_side:
    return 'other side declared'
  our_game = ours.contract.level >= GAME_LEVEL[ours.contract.strain]
  their_game = theirs.contract.level >= GAME_LEVEL[theirs.contract.strain]
  if their_game and not our_game:
    makes_game = bool(best_game_strains(table, ours.contract.declarer))
    return 'stopped short of a making game' if makes_game else 'stopped short'
  if our_game and not their_game:
    return 'bid a failing game'
  if ours.contract.strain != theirs.contract.strain:
    return 'other strain'
  return 'other level or doubling'


def main() -> None:
  """Bids, solves, scores, and reports; see the module docstring."""
  parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
  parser.add_argument('--deals', type=int, default=500)
  parser.add_argument('--seed', type=int, default=1)
  parser.add_argument('--output', type=pathlib.Path, required=True)
  parser.add_argument(
    '--epbot-home', type=pathlib.Path, default=DEFAULT_EPBOT_HOME
  )
  parser.add_argument(
    '--dds-library', type=pathlib.Path, default=DEFAULT_DDS_LIBRARY
  )
  parser.add_argument('--worst', type=int, default=40)
  parser.add_argument(
    '--bidder-source', type=pathlib.Path, default=BIDDER_SOURCE
  )
  args = parser.parse_args()

  site_bid = load_site_bidder(args.bidder_source)
  epbot = load_epbot(args.epbot_home / 'lib' / 'libEPBot.dylib')
  card = ConventionCard.read(args.epbot_home / 'cards' / EPBOT_CARD)
  solver = DoubleDummySolver(args.dds_library)
  random_source = random.Random(args.seed)

  records = []
  ours_results = []
  theirs_results = []
  our_distances = []
  their_distances = []
  # IMPs by which the site's bidder lands farther from par than EPBot does, by
  # the reason `classify_loss` gives.
  losses: collections.Counter[str] = collections.Counter()
  worst: list[tuple[int, Board, Result, Result, int]] = []
  for number in range(1, args.deals + 1):
    board = random_board(number, random_source)
    solution = solver.solve(board)
    table = solution.table
    auction = site_auction(site_bid, board)
    ours = score_auction(board, auction.calls, table, auction.marked)
    theirs = score_auction(board, epbot_auction(epbot, card, board), table)
    # Any distance from par is a misjudgment by one side or the other, and each
    # bidder bids both sides, so smaller is better.
    par = solution.north_south_par
    our_distance = abs(imps(ours.north_south_score - par))
    their_distance = abs(imps(theirs.north_south_score - par))
    our_distances.append(our_distance)
    their_distances.append(their_distance)
    excess = our_distance - their_distance
    if excess > 0:
      losses[classify_loss(ours, theirs, table)] += excess
    ours_results.append((board, ours))
    theirs_results.append((board, theirs))
    worst.append((excess, board, ours, theirs, par))
    records.append(
      {
        'board': dataclasses.asdict(board),
        'double_dummy': table,
        'north_south_par': par,
        'ours': dataclasses.asdict(ours),
        'our_rules': auction.rules,
        'epbot': dataclasses.asdict(theirs),
        'our_imps_from_par': our_distance,
        'epbot_imps_from_par': their_distance,
      }
    )

  args.output.mkdir(parents=True, exist_ok=True)
  with (args.output / 'deals.jsonl').open('w') as deals_file:
    for record in records:
      deals_file.write(json.dumps(record) + '\n')

  worst.sort(key=lambda entry: -entry[0])
  with (args.output / 'worst.txt').open('w') as worst_file:
    for excess, board, ours, theirs, par in worst[: args.worst]:
      hands = ' '.join(f'{seat}:{hand}' for seat, hand in board.hands)
      worst_file.write(
        f'board {board.number} dealer {board.dealer} '
        f'vul {board.vulnerability}, NS par {par}: '
        f'{excess} IMPs farther from par\n'
        f'  {hands}\n'
        f'  ours:  {" ".join(ours.calls)} -> {describe(ours)}'
        f' (NS {ours.north_south_score})\n'
        f'  EPBot: {" ".join(theirs.calls)} -> {describe(theirs)}'
        f' (NS {theirs.north_south_score})\n'
      )

  same_contract = sum(
    ours.contract == theirs.contract
    for (_, ours), (_, theirs) in zip(ours_results, theirs_results, strict=True)
  )
  pairs = list(zip(our_distances, their_distances, strict=True))
  lines = [
    f'{args.deals} deals, seed {args.seed}',
    *summarize('site bidder', ours_results),
    *summarize('EPBot SAYC', theirs_results),
    f'IMPs from par per deal: site bidder '
    f'{statistics.mean(our_distances):.2f}, '
    f'EPBot {statistics.mean(their_distances):.2f}',
    f'same contract on {same_contract} deals; site bidder closer to par on '
    f'{sum(1 for ours, theirs in pairs if ours < theirs)}, '
    f'farther on {sum(1 for ours, theirs in pairs if ours > theirs)}',
    'IMPs farther from par than EPBot, by reason:',
    *(f'  {reason}: {lost}' for reason, lost in losses.most_common()),
  ]
  summary = '\n'.join(lines)
  (args.output / 'summary.txt').write_text(summary + '\n')
  print(summary)


if __name__ == '__main__':
  main()
