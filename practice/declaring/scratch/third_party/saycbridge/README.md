# SAYC Bridge Knowledge Based Bidder, ported to Python 3

The Knowledge Based Bidder (KBB) from SAYC Bridge, vendored so the declarer
trainer can run it in the browser under Pyodide.

- **Source**: <https://github.com/eseidel/saycbridge>, branch `kbb`, commit
  `aef235aff4a925fc1c04d51462e5b2e2027c349b` (2013).
- **License**: BSD-3-Clause, in `LICENSE`; authors in `AUTHORS`.
  `src/third_party/enum.py` and `src/third_party/outputcapture.py` carry their
  own license headers.
- **Contents**: `src/core`, `src/kbb`, the helpers in `src/third_party`, and the
  bidder's tests (`src/core/tests`, `src/kbb/*_unittest.py`, `src/tests`,
  `scripts/test-sayc`). The z3b and GIB bidders and the web server code were
  left out.
- **Our glue**: `src/browser_entry.py` is not upstream code. It exposes
  `bid_deal`, a JSON-in, JSON-out entry point for the JavaScript side.

## Port to Python 3

The port keeps upstream's structure and style. Most edits are mechanical:
`print` calls, relative imports, `unittest2` replaced by `unittest`, and
`basestring`, `long`, and `StringIO` swapped for their Python 3 equivalents.

These edits preserve Python 2 behavior that Python 3 would otherwise change
silently:

- **Integer division**: `/` becomes `//` in
  `Card.suit_and_index_from_identifier`, `Deal.from_hex_identifier`,
  `Deal.from_old_identifier`, `Hand.tricks`, and `HandConstraints.median_hcp`.
  In `Hand.tricks`, `math.ceil(x / 2)` would otherwise round up where Python 2
  rounded down.
- **Lazy `map` and `filter`**: results that callers index, measure, test for
  truth, or scan more than once are wrapped in `list()`. Examples:
  `Knowledge.unbid_suits` and `their_bid_suits`, whose result is stored as
  longest-suit exceptions and re-scanned with `in`, and `Hand.sorted_cards`,
  whose lazy lambdas would all have seen the comprehension's last suit.
- **`Call.__cmp__`**: kept, with `__lt__`, `__le__`, `__gt__`, and `__ge__`
  delegating to it and a module-level `cmp` replacement.
- **`Hand._runnability`**: compared a card character to an integer (`card < 1`),
  which Python 2 always evaluated as false. The dead branch is commented out
  rather than left to raise.
- **`Logger.warn`**: becomes `Logger.warning`, since Python 3.13 removed `warn`.
- **Factory**: `src/factory.py` offers only the KBB, the sole bidder vendored.

The bidder iterates no dicts or sets, so Python 3's dict ordering cannot change
its rule-priority tie-breaks.

## Running the tests

Run from this directory:

```sh
python3 scripts/test-sayc -k -s
```

`-s` runs single-process. Under the macOS `spawn` start method, worker processes
never receive the logging handler, so a multiprocess run loses the bidder's
warnings. `src/kbb_baseline.txt` is upstream's recorded result. Upstream added
and edited a few expectations in `src/tests/test_sayc.py` after recording it, so
a few groups differ in test count.

The KBB unit tests that `test-sayc` leaves out run with
`python3 -m unittest kbb.handconstraints_unittest kbb.semanticbids_unittest kbb.interpreter_unittest`
from `src`. `core/tests/test_callexplorer.py` fails upstream too: its first case
builds `Call('')`.

## Changes beyond the port

The declarer trainer changes the bidder in a few places to reach game more
often. Each change carries a "Declarer trainer change" comment at the site.
`tools/compare_bidders.py` (beside `third_party/`) measures the bidder against
EPBot double dummy, and is how each change was judged.

- **`placement.py`** (ours): a captain who bids game where the KBB would pass,
  when the partnership owns the auction and its combined values warrant it.
  `browser_entry.py` consults it at default passes and at the "game is remote"
  passes, and marks its calls with `fallback: "placement"`. Over the captain's
  suit game, partner passes without consulting the KBB (`"partner_placed"`).
- **`kbb/bidder.py`**: only high-card points past the top of a hand's shown
  range disqualify it. Upstream also counted distribution points against that
  top, so a hand too strong for its own opening bid found no rule and passed.
- **`kbb/rules/competitive.py`**: balancing overcalls reach 16 points, and a
  balancing 1NT shows 12-16, where upstream stopped at 13 and 14 and left
  stronger hands no way to act in the pass-out seat.
- **`kbb/rules/base.py`**: no 5NT "to play". Partner never had a rule to answer
  it, so the auction ended there, in about one deal in 70. Two of the SAYC
  suite's slam positions, which expect 5NT in answer to a quantitative 4NT, now
  fail. 4NT "to play" comes only once the auction is past 3NT, as upstream's
  comment intends; upstream also raised partner's 3NT to 4NT, which partner
  passed.
