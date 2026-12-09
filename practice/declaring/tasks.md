# Trickery: tasks

Status key: `[ ]` not started · `[~]` in progress · `[x]` done · `[-]` dropped

## Backlog

- [ ] **Bidding judgment near game** {#game-judgment} — the auctions that still
      look wrong are judgment calls, about 60 IMPs per 1,000 deals in all:
      responder passing opener's new suit with 9 or 10 points, a 20- to 21-point
      hand with two doubletons opened at the one level and passed out, opener
      passing responder's invitational jump with extras. Each fix risks new
      losses, so measure each one, as `decision-details.md #bidder-yardstick`
      describes; `#captain` there has the examples' background.
- [ ] **Practice options** {#practice-options} — ideas offered to the owner but
      not chosen: redeal until the contract is game or higher, since partscores
      make thinner declarer practice; and a running score across a session
      against double-dummy par.
  - Open question: whether either is wanted. The owner picked the phone layout
    instead (2026-11-30).
- [ ] **Smoke test at phone width** {#phone-smoke-test} — `scripts/smoke.mjs`
      plays at laptop size only; at phone width it would tap where it now
      clicks. Its first-hand lead timing also starts late and under-reports.
- [ ] **Replay lines that read like a person's play** {#replay-line-order} —
      among equally good cards, `playOutDoubleDummy` takes the first suit in
      ♠♥♦♣ order, so a replay's declarer can cash winners in an order no one
      would choose. Every line is still a correct best line.
  - Note: one candidate is to prefer the suit the last trick was led in.
- [ ] **Room for browser zoom** {#browser-zoom} — the laptop layout needs about
      1,280px across: the table, 860px with its smallest cards, beside the 340px
      panel. Between that and the phone layout's 760px the page scrolls
      sideways, and a laptop at 125% to 150% browser zoom lands there. One route
      is a middle layout with the panel below the table; another is a size
      control remembered by the browser, for anyone who wants larger cards than
      the automatic size.
