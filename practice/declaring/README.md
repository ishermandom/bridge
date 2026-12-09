# Trickery: declarer practice

Live at <https://ishermandom.github.io/bridge/trickery/>.

Practice declarer play in the browser. Robots bid all four hands and turn the
table so you declare from South; robot defenders then play against you, and
after each hand a double-dummy review shows what best play would have made and
which cards cost tricks. Click a costly card to see why: the table replays best
play from there, after that card and after a better one, a card at a time.

Everything runs in your browser: a rule-based SAYC bidder (Python, run with
Pyodide) and Bo Haglund's double-dummy solver (compiled to WebAssembly), each in
background workers. The site is a set of static files.

## Playing

Click a card to play it, from your hand or dummy's when it's that hand's turn;
the hand to play from glows. Point at a call in the auction to see what the
bidder meant by it, and glance at the table's top-left corner for the last trick
until you or dummy play to the next one. The cards of the last trick play
themselves. The site is built for a laptop or desktop screen, and also works on
a phone held upright: tap where you'd point.

The robot defenders card the way a SAYC partnership would, so their spot cards
carry information: they lead fourth best from length and the top of a sequence,
and the first time they follow to a suit they signal attitude on partner's lead
(high encourages) and count on yours (high, then low, with an even number).

Every deal has an id, shown under the contract and kept in the page's address as
`?deal=…`. Opening the same address replays the same deal, and the robots answer
the same plays the same way, so a deal can be bookmarked, shared with a friend,
or tried again after a mistake. **Copy link** puts the address on the clipboard.

- **Undo** takes back your last card.
- **Claim** takes all the remaining tricks, or the number you choose, and is
  accepted when you could take them against any defense.
- **New deal** abandons this deal for the next one.

## Building

The site lives under `scratch/`, at the prototype bar. To build it you need
[Emscripten](https://emscripten.org/docs/getting_started/downloads.html) and
Node.js. From `scratch/`:

```sh
source /path/to/emsdk/emsdk_env.sh  # puts em++ on PATH
dds/build.sh                        # the solver, into src/generated/
npm install
npm run dev                         # a local server with live reload
```

`npm test` runs the unit tests; `npm run build` writes the static site to
`dist/`. With the built site served (`npx vite preview`), the smoke test
`node scripts/smoke.mjs http://localhost:4173/ 2 out.png` plays two hands in a
headless browser and reports robot timings and any page errors.

Pushing to `main` deploys the site to GitHub Pages at `bridge/trickery/`,
through `.github/workflows/pages.yml`.

## Design

`decisions.md` lists the main decisions in brief; `decision-details.md` holds
the reasoning and measurements behind them.
