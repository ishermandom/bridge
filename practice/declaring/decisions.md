# Trickery: decisions

The main decisions behind the declarer-practice site, a sentence or three each.
Each names who made it: the owner, or Claude where the owner left it open.
`decision-details.md` keeps the longer reasoning and the measurements, under the
same anchors.

- **Everything runs in the player's browser** {#browser-only} (owner): the site
  is static files, so any free static host can serve it. The double-dummy solver
  and the bidding robot run in WebAssembly inside Web Workers.
- **Prototype bar** {#prototype-bar} (owner): the code lives under `scratch/`
  and lands without code review. Tests still cover the game rules, scoring, and
  the robots, where a silent bug would do the most harm.
- **Large screens first** {#large-screens} (owner): the layout targets a laptop
  or desktop. Below 760 px wide, a simpler layout serves a phone held upright,
  for anyone taking the site for a spin; phones held sideways and tablets get
  the laptop layout and scroll.
- **Legible at a glance, without heaviness** {#legibility} (owner): the cards
  and their text grow with the window, and the ten shows as T, so every rank is
  one character and the corner index can be large. Ranks that line up in columns
  use a fixed-width font. Clarity comes from size and contrast rather than heavy
  bolding, so the look stays light.
- **Each hand is one fan, trumps first** {#hand-fan} (owner): a face-up hand is
  a single overlapping fan with no gaps between suits, each card's corner naming
  its rank and suit. Lining dummy's suits up above the declarer's, with gaps or
  placeholders for voids, was tried and set aside: the rows spread too far.
- **Robots bid with SAYC Bridge's knowledge-based bidder** {#bidder} (owner): a
  2013 rule-based SAYC bidder in Python, ported to Python 3 and run under
  Pyodide. Scripted auctions were ruled out.
- **EPBot is the bidder's yardstick** {#bidder-yardstick} (Claude): a harness
  bids the same random deals with our bidder and with EPBot, the engine inside
  BBA, and scores each by its distance from double-dummy par. Every bidder
  change is judged by that number.
- **A captain bids the games the rules miss** {#captain} (Claude): when the
  bidder would pass below game, a small placement layer adds partner's shown
  strength to its own and bids game if the total warrants it. With a fix that
  stops 5NT contracts, it closed about half the gap to EPBot; slams remain the
  bidder's weak spot. Invitations were tried and lost IMPs.
- **Robots defend by sampling layouts and solving them** {#defense} (Claude):
  each defender imagines 40 layouts consistent with what it can see and what the
  auction showed, solves each double dummy, and plays the best card on average.
  Among equally good cards it cards by SAYC convention, so its leads and signals
  carry their usual meaning, and it reads its partner's signals.
- **Defenders maximize average tricks** {#matchpoints} (owner): matchpoint
  scoring, where overtricks count, rather than maximizing the chance of beating
  the contract.
- **A single-threaded solver in each of several workers** {#solver-threads}
  (Claude): threads in WebAssembly need cross-origin isolation headers, which
  GitHub Pages can't send. Running one copy per worker gives the same
  parallelism without them.
- **The deploy builds everything from source** {#build-from-source} (Claude): no
  generated file is committed. The GitHub Actions workflow installs Emscripten,
  builds the solver, runs the tests, and then builds the site.
- **Hosted on GitHub Pages, at `bridge/trickery/`** {#hosting} (owner): it needs
  no new account and deploys on every push to `main`. The repository's Pages
  site keeps an index at `bridge/` so sibling tools can join it.
- **Named Trickery** {#name} (owner): a bridge word inside an everyday one, in
  the family of the owner's ruffdraft.
- **The declarer always sits South** {#seating} (owner): the table turns so
  whoever won the auction sits in the player's seat. Passed-out deals are dealt
  again.
- **A plain review after each hand** {#review} (owner): all four hands, the
  double-dummy table, and every card that cost its side a trick, with a replay
  of best play from any such card, after it and after a better one, to show why.
  Undo and claims are available during play, with claims checked against
  double-dummy defense.
- **Every deal has an id that seeds everything** {#deal-ids} (owner): the id in
  the URL fixes the hands, dealer, and vulnerability, and with the cards played
  so far it fixes each robot decision, so a link replays the same deal against
  the same defense. A later change to the bidder or robots can change the
  auction or the defense for an old link; the hands stay the same.
