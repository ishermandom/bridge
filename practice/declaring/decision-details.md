# Trickery: decision details

The longer reasoning, alternatives, and measurements behind `decisions.md`.
Anchors match that file's, so `decisions.md #defense` and `#defense` here are
about the same decision.

## Everything runs in the browser {#browser-only}

Rejected: a server that bids and solves. A server would ease the bidder problem,
since any Python or native bidder could run there, but it needs hosting that
stays awake and a process to maintain. The static site has no moving parts once
deployed.

Cost: the first visit downloads about 16 MB, 15 MB of it Pyodide (its
WebAssembly runtime plus the Python standard library); the solver is 370 KB and
the page itself under 1 MB. Served locally, the first board is ready in about
1.3 seconds; later boards are dealt and bid in the background while the current
one is played.

## Prototype bar {#prototype-bar}

The prototyping rules default to no tests. The owner asked to avoid
self-inflicted technical debt, so a small Vitest suite covers the rules most
likely to fail silently: legal plays and trick winners, the contract and
declarer an auction produces, scoring, turning the table, the solver wrapper's
meaning of its counts, and the robots' sampling and carding.

The suite is not wired into the repo's `run_tests.sh`: it needs the
Emscripten-built solver, which a fresh checkout doesn't have, and the Stop hook
would then fail in every session. Run it with `npm test`. The deploy workflow
runs it before every deploy.

The testing rules call for `node:test` outside DOM code. Vitest is used instead
because the sources are TypeScript with enums and extensionless imports, which
Node can't run directly; Vite already compiles them for the site.

## The bidder {#bidder}

Alternatives considered:

- **Scripted auctions**: deal hands to fit a library of written auctions. The
  auctions are always sensible, but there's less variety and no real competitive
  bidding. The owner ruled this out.
- **SAYC Bridge's newer bidder**: it needs the Z3 solver, which Pyodide doesn't
  include.
- **Ben**: neural networks in TensorFlow, plus native libraries, none of which
  run in Pyodide; also licensed under the GPL.

The knowledge-based bidder is plain Python (about 6,800 lines, BSD license), so
Pyodide runs it unchanged after the Python 3 port. The port's details live in
`scratch/third_party/saycbridge/README.md`. It reproduces upstream's recorded
Python 2 test results exactly (966 of 1204 positions then, 972 of 1213 now, the
extra positions added upstream later). An auction takes about 36 ms under
Pyodide.

Quality as ported, measured over 500 random deals double dummy (see
#bidder-yardstick for the later, sharper measure):

- 1% passed out; no crashes.
- Contracts make 72%, go down one 15%, down two or more 12%.
- **The main weakness**: with 25 to 32 combined high-card points, the declaring
  side stopped in a partscore on 43 of 46 deals. Many of these are "no-rule"
  passes, where no rule covers the position and the bidder passes by default
  (171 such calls across the 500 deals).
- Slams are rare (7 in 500) but sound.
- Balancing and competitive bidding are weak.

What the auction showed about each hand comes from the bidder's own record of
each call: a point range, a length range and honor requirement per suit (two of
the top three for a weak two, say), and whether the hand is balanced. The point
ranges are not hard bounds: about 11% of hands hold points outside their range,
because each rule counts points its own way (length points, support points, or a
notrump count). Nearly all misses are within two points, so the defenders'
sampler accepts two points of slack. Over 1,000 deals, length ranges failed for
0.5% of suits, and honor requirements and balance never did. The bidder's
weakest honor requirement, a "fourth-round stopper", failed one time in nine,
and any five-card suit meets it, so it isn't passed on.

## EPBot as the yardstick {#bidder-yardstick}

`scratch/tools/compare_bidders.py` bids the same random deals with our bidder
and with EPBot (the rule-based engine inside Edward Piwowar's BBA, playing its
SAYC card for both sides) and scores both auctions double dummy. EPBot's native
library is installed outside the repository, at `/Users/Shared/data/bridge/`, by
the session-analysis work that first drove it; the harness solves with a native
build of the same solver the site uses (`dds/build.sh native`).

The measure is each auction's distance from double-dummy par, in IMPs. A first
version compared the two bidders' scores head to head, but each bidder bids both
sides of its own auction, so one side's gain is the other's loss and the
head-to-head average says little. Distance from par counts every misjudgment, by
either side, against the bidder that made it.

Double dummy is a fair stand-in at game level: across 80,000 tournament
contracts, 3NT made 70% in real play against 66% double dummy, and four of a
major 67% against 65% ([Pavlicek](https://www.rpbridge.net/8j45.htm)).

Each change is judged on 1,000 deals at seed 2, the numbers recorded here, then
confirmed on a fresh 1,000 at seed 3. Paired runs over the same deals show
exactly which auctions a change moved. The harness's breakdown by reason sums
IMPs lost without the ones gained, so a category can look large and still come
out even: competitive auctions cost about 400 IMPs gross per 1,000 deals but
break even with EPBot net. The bidder's own SAYC suite
(`scripts/test-sayc -k -s` in the vendored directory) guards the rules against
regressions.

## The captain {#captain}

The ported bidder already has generic game rules, but two things kept them from
firing. Each call is claimed by exactly one rule for its meaning, so a specific
rule that rejects the hand blocks the generic one; and the generic rules count
partner at his minimum. The bidder then found no rule and passed.

Research on how other bidders handle later rounds pointed to the textbook
captain: the partner who knows more places the contract
([GIB's paper](https://arxiv.org/pdf/1106.0669) describes default rules and
simulation layered on a rule base; the
[saycbridge z3 bidder](https://github.com/eseidel/saycbridge/blob/master/src/z3b/natural.py)
uses the same combined-point thresholds). `placement.py` is that captain, kept
deliberately small: it steps in only at a pass, only when the partnership owns
the auction below game, and only ever bids game.

Its thresholds follow Pavlicek's studies of real and double-dummy results: 3NT
at 24 combined high-card points
([rpbridge.net/9z64](https://www.rpbridge.net/9z64.htm)), four of a major at 25
counting support points, five of a minor at 29
([rpbridge.net/ac01](https://rpbridge.net/ac01.htm)). Lowering the major and
minor thresholds by a point bid 57 more games per 1,000 deals for no change in
distance from par, so the textbook values stand.

Two rule fixes went with it, both listed in the vendored README: a hand's
distribution points no longer count against the top of its shown range, and
balancing overcalls and 1NT reach 16 points.

The captain first stepped in only once both partners had bid. It now needs only
a bid from partner, so it also answers a preempt, raises after its own takeout
double, and advances an overcall. It also counts a long, strong major of its own
(seven cards, or six with two of the top three honors) as a trump suit. Over a
suit game the captain bid, partner passes when the opponent does: partner's
rules sometimes read such a game as a new suit and bid on, as with 3♣–4♠–5♣. The
captain's 3NT stays open to correction, since partner's rules pull it to four of
a major on a fit the captain couldn't see, and that gained.

With the captain's games, a separate fix to the rules matters for how auctions
look: the bidder no longer bids 5NT to play (see the vendored README). It did so
with 30 to 32 combined points, and partner had no rule to answer, so about one
auction in 70 ended in 5NT.

Over 1,000 random deals (seed 2):

| Bidder                        | IMPs from par | Games bid | Games made |
| ----------------------------- | ------------- | --------- | ---------- |
| Ported, unchanged             | 5.12          | 303       | 77%        |
| With the first captain        | 4.95          | 386       | 73%        |
| No 5NT, captain after partner | 4.88          | 403       | 75%        |
| EPBot, SAYC                   | 4.68          | 443       | 67%        |

On a fresh 1,000 deals (seed 3), the last two changes moved the bidder from 4.83
to 4.73 IMPs from par, against EPBot's 4.33.

**Invitations didn't pay.** The captain tried inviting with three of a major or
2NT when the partnership looked one or two points short of game. Partner
answered by the captain's own measure, accepting with two or more points beyond
what the inviter had credited. Partner's rules couldn't answer: they read an
invitation as counting the inviter's partner at a minimum, which overstates the
inviter. Accepted invitations gained 16 IMPs over 8 deals, but declined ones
lost 53 over 55, by leaving the partnership a level higher: 3♥ where 2♥ made, or
2NT where a suit partscore made. Major-suit invitations alone came to −2.

What remains, by size: missed slams, which are out of scope, then games stopped
short of on judgment calls, and wrong strains. Excluding slams, the bidder is
within about 0.1 IMPs a deal of EPBot.

## Robot defense {#defense}

Each robot decision:

1. **Imagine layouts.** Deal the cards the defender can't see among the hands it
   can't see, consistent with its own cards, dummy's, the cards played, the
   suits each player has shown out of, what the auction showed (see #bidder),
   and partner's signals. A card only one hidden hand can hold goes there
   directly, so sampling stays uniform and fast however many voids have shown
   up. If too few layouts fit, the remaining samples drop partner's signals,
   then the point range, then the rest of the auction's picture. Voids proven in
   play always hold.
2. **Solve each** double dummy, getting the trick count for every legal card.
3. **Play the best average.** Among equal cards, card by SAYC convention (see
   `scratch/src/robots/carding.ts` for which card when). A tie across suits goes
   to a random suit, so the robots don't always discard from the same one.

Carding matters for a declarer-practice site because reading the defenders' spot
cards is part of declarer play: the Rule of 11 needs a fourth-best lead, and
counting a suit leans on the defenders' count signals. Robots that always played
their lowest equal card gave wrong information, such as the 2 led from K8742.
Signals cost nothing here, since the robot chooses only among cards that average
exactly the same tricks across its layouts; a spot card that might matter in
even one layout isn't tied, and the robot plays it as the solver says.

When all legal cards are interchangeable in every layout (touching cards, with
nothing between them outstanding), the robot plays at once without solving.

The defender never reads the real deal beyond what it can see. That separation
is the whole difference between a fair robot and one that sees through the backs
of the cards.

**Measuring the defense.** `scratch/tools/defenseCheck.test.ts` bids deals with
the site's bidder and has a double-dummy declarer play against the robots; every
trick declarer takes beyond the double-dummy count is one the robots gave away.
Some of that is unavoidable, since double-dummy defense sees every card. Over
400 deals the robots gave away 0.54 tricks a deal, about 43% of them at the
first trick, mostly on the opening lead, which is made blind. Measured the same
way:

- **The auction's picture** is worth 0.13 tricks a deal (standard error 0.05,
  200 deals): hidden from the robots, they gave away 0.64.
- **Reading partner's signals** showed no measurable gain: 0.02 tricks a deal
  (standard error 0.02, 400 deals), changing one deal in ten. A first 200 deals
  suggested 0.045; the next 200 showed none. It stays because robots that signal
  to each other should read each other, and it costs nothing measurable.
- **More samples for the opening lead** didn't help: 120 layouts instead of 40
  gained 0.005 tricks a deal (standard error 0.022, 200 deals), and would triple
  the wait before every hand. Most of the lead's cost is the blindness itself.

Known weaknesses, accepted for now:

- **Over-optimism**: each layout is solved as if the defender would know it, so
  a robot sometimes picks a play that only works if it guesses right later.
- **No inferences from declarer's play**: the robots don't reason about why
  declarer chose a line.

Speed: a full-deal solve averages about 24 ms under Node. With 40 samples per
decision spread over up to six workers, the opening lead takes about 0.8 seconds
on a 10-core laptop and later decisions less. A robot card shows after at least
0.45 seconds (1 second when it leads to a new trick), so the player sees each
card land.

## Matchpoint objective {#matchpoints}

Averaging tricks values every overtrick. The alternative, the share of layouts
in which the contract is beaten, suits IMP scoring. In practice the best choice
depends on the contract and the auction; average tricks is the simple default.

## Solver threading {#solver-threads}

The upstream WebAssembly build of the solver (DDS 3, Apache-2.0) uses threads,
which need `SharedArrayBuffer` and so cross-origin isolation. Upstream works
around GitHub Pages with a service worker that injects the headers; a
single-threaded build per worker avoids that machinery altogether.

Two build details matter. The solver is pinned to one upstream commit in
`scratch/dds/build.sh`. Its stack is raised to 4 MB, because the double-dummy
table function holds about 70 KB of batch structures on the stack, past
Emscripten's 64 KB default; at the default the first table computed crashes with
an out-of-bounds memory access.

## Building from source {#build-from-source}

Committing the built WebAssembly would spare the deploy from installing
Emscripten (a few minutes per run), but it puts build products in git and lets
them drift from the source. The workflow pins Emscripten 7.0.1, the version the
site was built and tested with.

## Hosting {#hosting}

Any static host works. The site uses relative paths, so it runs from any folder;
it was checked from `/bridge/trickery/` on a plain static server. Render's
static sites would work too, but their builds would need Emscripten installed
there as well, and they can't sit under one shared address with sibling tools.

The repository's Pages site is `https://<owner>.github.io/bridge/`, and it holds
more than this app: an index page at the root (`github_pages/`) and each tool in
a folder of its own, Trickery at `trickery/`. A Pages deploy replaces the whole
site, so one workflow, `.github/workflows/pages.yml`, builds every tool and
assembles them into a single bundle; its header says how to add a sibling. The
app went into its folder before the first deploy, so no shared link ever pointed
at the bare `bridge/`.

## Review and claims {#review}

The review solves the position before every card played and reports how many
tricks each card cost its side against best play. Defenders' costly cards are
shown too, which explains how a contract made when it shouldn't have.

A claim states how many of the remaining tricks declarer takes, the trick in
progress included. It's accepted when declarer can take at least that many
against double-dummy defense, assuming declarer then plays perfectly. Undo takes
back the player's last card and every robot card after it; the robots then
choose again, possibly differently.

## Interface {#interface}

A pass through every state of a hand in both color schemes, from a designer's
seat, found one real bug and several rough edges. What came of it:

- **Face-down dummy**: before the opening lead, dummy's backs lay out at full
  width and pushed East off the table. They now fan like the defenders' stacks.
- **Bid meanings**: a native tooltip, slow to appear and in the bidder's raw
  notation (`12-21 hcp, 0-3C 4+D 5+H 0-3S (opened)`), gave way to a line under
  the auction that answers at once, in plain words: `12–18 HCP · 5+♥ · 4+♦`,
  `Stayman: asks for a four-card major · 8+ HCP`. Passes that show nothing have
  no meaning to point at.
- **The trick and the last trick**: the four cards now sit apart in a diamond,
  and the previous trick stays readable in the table's top-left corner.
- **Whose turn**: the hand to play from glows, which matters most when the turn
  passes to dummy.
- **Revealed defenders**: after play, East and West show as compact hand
  diagrams, one line of ranks per suit. Card faces in the narrow side columns
  overflowed the table whenever a defender held a long suit.
- **Controls**: New deal is available mid-hand, and Claim defaults to all the
  remaining tricks, the usual case. The last trick's forced cards play
  themselves.
- **Waiting**: the first deal's few seconds show an empty table with a status
  line rather than a bare page.

## Deal ids {#deal-ids}

A deal id is eight characters from Crockford's base-32 alphabet (digits and
lowercase letters without i, l, o, or u), about a trillion possibilities, drawn
from the browser's cryptographic random source. Any short URL-safe string works
as an id too, so a typed `friday-1` names a deal like any other.

Everything random derives from the id through a seeded generator (the cyrb128
hash feeding sfc32, both public domain), each use under its own seed so the uses
never disturb one another:

- `<id>/deal`: the shuffle, then the dealer, then the vulnerability.
- `<id>/defense/<cards played so far>`: one robot decision. Keying on the play
  rather than drawing from one long stream makes an answer depend only on the
  position, so undoing and replaying a card meets the same defense.
- `<id>/redeal/<n>`: the id to try next when a deal is passed out. The board
  actually played carries its own id, which is what the URL shows, so a link
  never depends on the bidder passing out the deals before it.

Nothing else is random. The bidder is deterministic given the hands, the
solver's answers are exact, and the worker pool returns results in request
order, so the number of workers and the machine's speed don't matter. Two visits
to the same link were checked to produce identical auctions, all 52 cards, and
results.

What a link fixes depends on what changes. The hands, dealer, and vulnerability
depend only on the dealing code, which has no reason to change. The auction
depends on the bidder and the defense on the robots, so improving either can
change what an old link plays. Versioning the ids would freeze old links at the
cost of keeping old code paths; for a practice tool, a deal that plays slightly
differently after an improvement seemed the better trade.
