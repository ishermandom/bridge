# Declarer practice: decision details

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

Quality, measured over 500 random deals double dummy:

- 1% passed out; no crashes.
- Contracts make 72%, go down one 15%, down two or more 12%.
- **The main weakness**: with 25 to 32 combined high-card points, the declaring
  side stopped in a partscore on 43 of 46 deals. Many of these are "no-rule"
  passes, where no rule covers the position and the bidder passes by default
  (171 such calls across the 500 deals).
- Slams are rare (7 in 500) but sound.
- Balancing and competitive bidding are weak.

What the auction showed about each hand (a point range and a length range per
suit) comes from the bidder's own record of each call. These ranges are not hard
bounds: about 11% of hands hold points outside their range, because each rule
counts points its own way (length points, support points, or a notrump count).
Nearly all misses are within two points, so the defenders' sampler accepts two
points of slack.

## Robot defense {#defense}

Each robot decision:

1. **Imagine layouts.** Deal the cards the defender can't see among the hands it
   can't see, consistent with its own cards, dummy's, the cards played, the
   suits each player has shown out of, and the auction's point and length
   ranges. A card only one hidden hand can hold goes there directly, so sampling
   stays uniform and fast however many voids have shown up. If too few layouts
   fit the auction's ranges, the remaining samples drop the point range, then
   the length ranges. Voids proven in play always hold.
2. **Solve each** double dummy, getting the trick count for every legal card.
3. **Play the best average.** Among equal cards, lead the top of a sequence of
   honors, otherwise play the lowest. A tie across suits goes to a random suit,
   so the robots don't always discard from the same one.

When all legal cards are interchangeable in every layout (touching cards, with
nothing between them outstanding), the robot plays at once without solving.

The defender never reads the real deal beyond what it can see. That separation
is the whole difference between a fair robot and one that sees through the backs
of the cards.

Known weaknesses, accepted for now:

- **No signals**: defenders neither give nor read attitude or count.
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

Any static host works. The site uses relative paths, so it runs from a GitHub
Pages project URL (`https://<user>.github.io/bridge/`) as well as from a domain
root. Render's static sites would work too, but their builds would need
Emscripten installed there as well.

## Review and claims {#review}

The review solves the position before every card played and reports how many
tricks each card cost its side against best play. Defenders' costly cards are
shown too, which explains how a contract made when it shouldn't have.

A claim states how many of the remaining tricks declarer takes, the trick in
progress included. It's accepted when declarer can take at least that many
against double-dummy defense, assuming declarer then plays perfectly. Undo takes
back the player's last card and every robot card after it; the robots then
choose again, possibly differently.
