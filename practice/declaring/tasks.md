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
      plays at laptop size only. At phone width it would need to tap each card's
      visible strip, since the next card covers its center. Its first-hand lead
      timing also starts late and under-reports.
