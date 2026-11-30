# Trickery: tasks

Status key: `[ ]` not started · `[~]` in progress · `[x]` done · `[-]` dropped

## Backlog

- [ ] **Invitations** {#invitations} — the largest remaining bidding gap is
      games missed on judgment: combined values near a threshold, where a
      textbook pair would invite. The captain never invites, because partner's
      rules wouldn't know how to answer. See `decision-details.md #captain`.
  - Note: measure with `scratch/tools/compare_bidders.py` (IMPs from par against
    EPBot), 1,000 deals at seed 2 for comparison with the recorded numbers, and
    run the bidder's own SAYC suite (`scripts/test-sayc -k -s` in
    `scratch/third_party/saycbridge/`) as a regression guard.
- [ ] **Competitive bidding** {#competitive-bidding} — after missed games, the
      next-largest gap to EPBot is auctions where the wrong side ends up
      declaring: missing overcalls, balancing, and doubles. The balancing ranges
      are widened; direct-seat action and doubles are untouched.
- [ ] **Pass more of the auction's picture to the defenders** — the bidder also
      tracks balanced shape and stoppers, which would sharpen the sampled
      layouts.
- [ ] **Defensive signals** — attitude and count, given and read.
