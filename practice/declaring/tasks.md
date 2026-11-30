# Trickery: tasks

Status key: `[ ]` not started · `[~]` in progress · `[x]` done · `[-]` dropped

## Launch

**Goal:** the site live on GitHub Pages for the owner's friend.

- [ ] **Push the deploy workflow** {#push-workflow} — owner only: the sandbox's
      GitHub token lacks the `workflow` scope, so it can't push the commits that
      add `.github/workflows/pages.yml`. Push `main` from a machine whose
      credentials have that scope.
- [ ] **Turn on GitHub Pages** {#enable-pages} — owner only: in the repository
      settings under Pages, set the source to "GitHub Actions". The workflow
      deploys on each push to `main` that touches the site's sources, to
      `bridge/` with Trickery at `bridge/trickery/`.
- [ ] **Watch the first deploy** {#first-deploy} — the workflow has never run;
      check its first run and fix whatever the CI environment differs on.
      Depends on #push-workflow and #enable-pages.

---

## Backlog

- [ ] **Invitations** {#invitations} — the largest remaining bidding gap is
      games missed on judgment: combined values near a threshold, where a
      textbook pair would invite. The captain never invites, because partner's
      rules wouldn't know how to answer. See `decision-details.md #captain`.
  - Note: measure with `scratch/tools/compare_bidders.py` (IMPs from par against
    EPBot), 1,000 deals at seed 2 for comparison with the recorded numbers.
- [ ] **Pass more of the auction's picture to the defenders** — the bidder also
      tracks balanced shape and stoppers, which would sharpen the sampled
      layouts.
- [ ] **Defensive signals** — attitude and count, given and read.
