# Declarer practice: tasks

Status key: `[ ]` not started · `[~]` in progress · `[x]` done · `[-]` dropped

## Launch

**Goal:** the site live on GitHub Pages for the owner's friend.

- [ ] **Turn on GitHub Pages** {#enable-pages} — owner only: in the repository
      settings under Pages, set the source to "GitHub Actions". The workflow
      `.github/workflows/declaring-pages.yml` deploys on each push to `main`
      that touches `practice/declaring/`.
- [ ] **Watch the first deploy** {#first-deploy} — the workflow has never run;
      check its first run and fix whatever the CI environment differs on.
      Depends on #enable-pages.

---

## Backlog

- [ ] **Bid games with game values** {#bidder-games} — the main bidder weakness:
      with 25–32 combined points the bidder stopped in a partscore on 43 of 46
      deals. Start from its "no-rule" passes. See `decision-details.md #bidder`
      for the measurements.
  - Note: the measurement harness (bid random deals, solve double dummy) was a
    throwaway script; rebuilding it is the first step, so each change can be
    measured.
- [ ] **Pass more of the auction's picture to the defenders** — the bidder also
      tracks balanced shape and stoppers, which would sharpen the sampled
      layouts.
- [ ] **Defensive signals** — attitude and count, given and read.
