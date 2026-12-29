# Session analysis — digitization tasks

Implementation tracker for the scoresheet digitization pipeline. Design and
rationale live in [spec.md](spec.md), [models.md](models.md), and
[travellers.md](travellers.md); this file tracks work, not decisions.

Status key: `[ ]` not started · `[~]` in progress · `[x]` done · `[-]` dropped

The phases follow the spec's build order: the pure-logic core first (zero OCR,
fully testable, de-risks everything downstream), then extraction, the traveller
subsystem (parsing, reconciliation, acquisition), ingest, and the review UI.

---

## Pending review

**Goal:** drain the deferred-review queue, so that nothing on `main` stays
unread.

- [ ] Review each module under `session_analysis/unreviewed/` and move it up
      into `session_analysis/` with its test beside it.
  - Note: the directory is the queue — it lists itself, so nothing here names
    the modules and nothing can fall out of step with what is actually pending.
    `unreviewed/__init__.py` covers what the directory means and what leaving it
    takes.
  - Note: two `/code-review high --fix` rounds have already run over the
    reconciliation join, so the automated sweep is done and what is left is
    judgment. Both rounds' remaining findings are TODOs at the lines they
    concern.
  - Note: eighteen `/code-review high` rounds then ran over the change that had
    the model read the sheet's layout, converging: the last found no correctness
    defect. Weight the tail lightly — rounds twelve to seventeen each found
    defects mostly in the previous round's fix rather than in the change, and
    three times a proposed tightening would have broken real pages, which
    measurement caught. The thresholds in `rule_grid` and `sheet_geometry` carry
    their measurements in comments for that reason; read those before retuning
    any of them.
  - Note: five more such rounds ran over the auto-reconcile join, and the first
    four each found a real defect in the previous round's fix — all in the rule
    deciding whether a session's enrichment stands. The rule is worth reading on
    its own terms rather than trusting the round count: a capture is withdrawn
    when its file is gone, and a capture still on disk that a run placed nowhere
    holds the session rather than rejoining it.
  - Note: `ingest` now drives three stages — the scans, the capture matching,
    and the join — and has grown to around 760 lines. Keeping the join there
    rather than in a module of its own was settled with the user, but on a
    smaller expected addition than it turned out to be, so the split is worth
    weighing again at review.
  - Note: the design is settled — the `CaptureReference` on `Source`, matching
    our row on the configured full name and its surname, leaving the ACBL player
    number uncarried, leaving a disputed field unfilled, searching
    transpositions for swaps, keeping the declarer out of that search, and
    rewriting the findings a run owns. All were put to the user and agreed, so
    what remains is whether the code does what those decisions say, not whether
    the decisions were right. Each is argued where it is implemented;
    #disagreement-in-practice and #swap-detection-in-practice revisit two of
    them against real sessions rather than in review.
  - Note: `scratch/reconciliation_against_captures.py` re-runs the join over the
    real captures, which is the evidence the fixtures cannot give.
  - Note: the acquisition command's shape was likewise settled with the user
    before it was written — a required `--player-number` rather than a
    configuration file, every source fetched by default with `--source` to
    narrow, a failed source reported and stepped over rather than aborting the
    run, and a nonzero exit when one fails. The player number stayed a flag
    because the shared configuration
    [travellers.md](travellers.md#configuration) wants did not exist yet;
    auto-reconcile has since built it, so repointing the flag at it is the
    tracker item below rather than an open question.
  - Note: that command has run against the live sites, not only against its test
    double. Its first run, on 2026-08-24, stored both club captures while both
    ACBL sources failed on Cloudflare, which exercised the failure-containment
    path for real; after the ACBL fetch was reworked, the same date fetched all
    three sources in about fifteen seconds. Both paths have therefore been seen
    end to end.
  - Note: expect the ACBL fetch to be uneven rather than instant. Cloudflare's
    challenge is sometimes harder, and a run that draws one waits out the full
    sixty seconds before retrying on a fresh tab, which the warning line names.
    A minute-long run that ends in captures is working, not stuck.
  - Note: the queue is seven modules and about 4,700 lines with their tests,
    having gone from three to seven in one session — and it is meant to keep
    growing for now. Deferring review is a deliberate tactic while the pipeline
    is being taken end to end for the first time, so a session that finds the
    queue long should keep building rather than stop to drain it. The count is
    here to be watched, not yet acted on.
  - Note: when draining does start, the spine's four — `ingest`,
    `scan_decoding`, `session_keys`, and `session_matching` — were written in
    one session and read fastest as one sitting.
  - Note: the ingest spine — `ingest`, `scan_decoding`, `session_keys`, and
    `session_matching` — landed the same way. Its design was settled with the
    user before it was written: the geometry on `SheetImage` rather than
    `Source`, a provisional key renamed at review rather than a stable id, the
    key derived from the footer alone with the time of day riding in the footer
    text, the capture match reading the date alone, every page of a scan
    container digitized as its own sheet, and failures moved to
    `scoresheets/failed/` with a sidecar. Each is argued where it is
    implemented, so what remains is whether the code does what those decisions
    say.
  - Note: the spine has now been run against real scans, which answered three
    things the tests could not:
    - A phone scan needs almost no dewarping — Google's ML Kit scanner rectifies
      and crops before writing the PDF.
    - The file states the day it was taken, in the PDF's own `/CreationDate`.
    - A real footer normalizes as expected: `PABC mon.` on 8/31 gives
      `pabc-mon-2026-08-31`.
  - Note: the double-dummy comparison has been checked against real published
    analysis, not only against its fixtures. Over the 2026-08-31 session the
    solver's minimum across the leader's thirteen possible leads matched the
    club's own published cell on all 24 boards, which exercises the seat, strain
    and rank mappings in `double_dummy_solving` at once. The sign convention was
    checked the same way: across 47 real boards, no board we declared had `PLAY`
    above `DD` and none we defended had it below.
  - Open question: whether `reconciliation.py` wants splitting. At 1076 lines it
    is the project's longest module, though only a little past
    `club_html_parsing.py`, so it is a judgment call rather than a clear
    problem. Merging the sources apart from joining them to the sheet is the
    seam that was considered and left alone while the two were being written
    together; review is the moment to settle it.
  - Open question: whether `transcript.py` wants splitting too. It carries three
    concerns — assembling the transcript, spelling the sheet's notation, and the
    command that finds records and opens the page — and the edits queued next
    for it, #recap-by-player and #score-in-game-units, touch only the summary
    and the spelling.

---

## Extraction follow-ups (deferred)

**Goal:** a sheet image becomes the vision model's compact per-board string
output, parsed into the canonical model.

- [ ] Experiment: have the vision model interpret a missing date instead of
      leaving it to the parser. Validate quality before adopting — this is a
      trial, not a settled direction. {#model-reads-the-date}
  - Rationale: the date is often not written on the sheet at all, and a vision
    model can plausibly infer it from available context in a way static code
    can't do accurately.
  - Note: a real sheet exercises this now. The tournament scan's footer states
    no date, so both of its sessions filed as `unnamed-<hash>` records instead
    of under a session key — which is also what leaves them unmatchable to a
    traveller, since matching reads a capture's date.
  - Note: a date supplied by hand does not survive re-digitizing. It is set on
    the record rather than derived from anything the scan carries, so reading
    that scan again files the session unnamed once more and loses the traveller
    it had been joined to.
  - Note: #date-from-scan is the other candidate for this gap, and weighs the
    two against each other.
- [ ] Check the fitted layout reading on a real scan of a multi-panel form.
      {#fitted-layout-other-forms}
  - Rationale: fitting every image to the model's limits (spec.md #image-limits)
    put the 6/29 sheet's right border on the printed rule in six readings of six
    and cleared its footer by at least 20 pixels — but that is one sheet, on the
    custom single-panel form. The vendor forms in `samples/` lay their panels
    out differently: two side by side, a few pixels apart on Bridge Buddy's and
    sharing one divider on Baron Barclay's, or four in a 2×2 grid on both teams
    forms. Each layout puts panel borders mid-page, where snapping a border onto
    its printed line has less room to work: the search reaches a share of the
    panel's width, so a narrow panel gets a short reach, and its interior rules
    sit close to its borders.
  - Note: it needs a high-resolution scan, not the samples. The samples are
    small vendor images that never exceeded the limits, so they cannot show the
    fitting doing anything. The archive's Swiss teams sheet from 9/14 is the
    likely candidate. The comparison harness's `cut` command is enough on its
    own, since the strip set's manifest records the geometry;
    `scratch/README.md` shows how to run it.
  - Note: two risks the fitting does not remove by construction.
    - **A border can snap to the wrong line.** The snap takes the nearest
      printed line in reach, so a border reported far enough inside a panel can
      still land on an interior rule. On the custom form, a left border reported
      more than about 22 pixels inside the table lands on the `Bd` column's
      inner rule and crops the board number from every strip.
    - **The footer is measured against nothing.** On the fitted 6/29 cuttings
      its top sat at the handwriting's top edge, and the strip padding supplied
      the whole 20-pixel margin above it.
- [ ] Raise an issue for an announcement marker that carries no text.
      {#empty-announcement-marker}
  - Rationale: `parsing._parse_announcement` turns any form it does not
    recognize into an `OTHER` announcement holding the raw text, so a novel form
    never fails. A bare `^` or `_` is not a novel form but an empty one, and it
    passes as a real announcement with nothing flagged. On the 2026-09-28 sheet,
    board 7 had a 2S bid written in late as a small superscript beside 2D. The
    record carried `2D^` followed by a separate `2S` call, until review removed
    the empty mark.
- [ ] Show a reviewer what a voting disagreement actually differs on.
  - Rationale: `voting.py` quotes each candidate's `raw` text, but parsing moves
    a board's circle and a call's parentheses (which mark it as the opponents')
    out of `raw` into their own fields. Two runs that differ only there read as
    identical: a circled board against an uncircled one prints `'9' vs '9'`, and
    an opponent's call against ours prints `'3N' vs '3N'`. The reviewer is told
    to resolve a difference the message hides.
  - Note: seen in the Sonnet 5.5 comparison on the 9/24 sheet's boards 9 and 15.
    The same gap holds for anything the vote compares that `raw` leaves out.
- [ ] Tell the extraction prompt that a crossed-out circle counts as no circle.
  - Rationale: its `#markup` rule drops scratched-out content but names no
    marks, and on 2026-10-26 a crossed-out circle was transcribed as a real one.
- [ ] Tell the extraction prompt that a digit written over a printed board
      number replaces it.
  - Rationale: the prompt says only to transcribe the number as written. On the
    6/29 sheet, Opus 5.6 at `high` read two such corrections in just 4 runs of
    10, though it read them in all 10 at `xhigh` (measurements.md
    #model-choice). A missed correction files two boards under each other's
    numbers.
  - Note: any prompt change retires the comparison's stored runs
    (scratch/README.md #stored-workload), so make this change together with the
    crossed-out circle's.
- [ ] Parse a contract cell that writes the double after the declarer.
  - Rationale: models.md `#contract-parsing` reads the penalty only before the
    declarer, but the user sometimes writes it after — `2SE*-4` on 2026-10-22,
    `4SEx-1` on 2026-12-05. Each cell failed to parse and was rewritten by hand
    in review, though neither reading is ambiguous.

---

## Reconciliation ✓

**Goal:** capture the travellers as a game-record database and join them to the
digitized sheet — enriching it with the deal, matchpoints, and pair identities,
and surfacing disagreements and row swaps. Design in
[travellers.md](travellers.md).

The join is `unreviewed.reconciliation.reconcile_session`, taking the sheet,
every traveller covering it, and the configured player name;
`unreviewed.deal_checks` holds the deal and opening-lead integrity checks.
Deciding which travellers cover a session belongs to acquisition, below.

---

## Traveller acquisition

**Goal:** get travellers into the pipeline — auto-fetch where possible, manual
save otherwise — and auto-reconcile when one lands. Design in
[travellers.md](travellers.md#acquisition).

`fetch_travellers` drives a date's fetch and the store pass that follows it.
`unreviewed.session_matching.match_travellers` then places each stored capture
against the sessions on hand: it narrows them by the capture's date, then checks
the sheets' opening leads against the capture's deals. travellers.md `#matching`
covers why it reads those and not the event name. The ingest command runs both
on its way past and then joins each pending session to the travellers now
covering it, as `unreviewed.ingest.reconcile_pending_sessions`. So neither a
capture saved by hand nor the reconciliation a match sets off needs a command of
its own.

Every ACBL fetch launches its browser in a Linux virtual machine, which
`vm/start.sh` builds on first use. The club capture route needs no browser at
all, so a run that returns club captures and no ACBL ones may be reporting the
environment rather than a fault.

- [ ] Stop every run from reporting the captures known to hold no boards.
      {#capture-diagnosis}
  - Rationale: `traveller_store` reports `capture_held_no_boards` for every
    capture that stores nothing, and several captures on disk are kept precisely
    because they hold none — travellers.md `#which-real-capture` names them and
    why. `1430431` is a saved login page, and `1484015` and `1515800` are team
    games whose pages carry no per-board rows. So every fetch and ingest run
    ends with one complaint per such capture, none of them ever actionable,
    which is how a summary teaches its reader to skim. The noise is also why
    `has_fetch_failures` ignores issues — a workaround rather than an answer.
  - Open question: whether to suppress a known-barren capture, file it somewhere
    the store does not walk, or have the store say quietly why it is barren. The
    parse already distinguishes the causes — a gated page wants re-fetching,
    where a team game's page simply has no rows — and the store drops that
    distinction, so any fix needs it carried outward. Deleting the captures
    would lose examples the parsers' tests describe.
- [ ] Date a club hand record whose export states no date.
  - Rationale: the 2026-11-13 Friday game's `D261113M.pbn` is
    TheCommonGame.com's BridgeComposer export byte for byte, and that export
    leaves `%HRTitleDate` as `0`, naming the date only in
    `%HRTitleEvent "FRI 11/13/2026"`. `club_pbn_parsing` reads no date from it,
    so the capture matches no session and every run warns `undated_capture`.
  - Note: that session took its deals from the same export, downloaded by the
    user and filed in `bridge-private` under
    `travellers/raw/club/thecommongame/` with its date line filled in. Once the
    club's own file can be dated, that copy is redundant.
  - Open question: where the date comes from — the event title's `MM/DD/YYYY`,
    which a downloaded copy also carries, or the club's file name, which encodes
    it (`D261113M`) but only for captures fetched from the club.
  - Note: the title is not always there to read. The 2026-12-13 holiday game's
    `D261213A.pbn`, another BridgeComposer export, leaves the event title and
    every `[Date]` tag empty too, so its file name is the only date it carries.
- [ ] Share one browser across a run's two ACBL surfaces.
      {#share-one-acbl-browser}
  - Rationale: `fetch_club_travellers` and `fetch_tournament_travellers` each
    build a `BrowserFetcher` of their own, so a run that fetches both launches
    two browsers and clears two challenges. The 8/24 run shows it plainly —
    "browser up" twice, on ports 55907 and 55955.
  - Note: the cost is about five seconds of a fifteen-second run, so this is
    tidiness rather than a problem. `cloudflare_fetching.BrowserFetcher` is
    public, so the command can open one and hand its `fetch` to both surfaces.
- [ ] Reach an ACBL team game's per-board results. {#acbl-team-boards}
  - Note: a team game's page can list its session with no sections, and
    `acbl_club_parsing` then reports `no_per_board_results`. A team page that
    does carry sections would be read exactly as a pairs page is. No capture has
    exercised that path, and such a page's scores would presumably be IMPs
    (#score-in-game-units).
  - Note: a team page without sections still links onward. `1515800`, the
    2026-09-14 Swiss's page, lists the same three files a pairs page does: a
    hand-record PDF, a hand-record PBN, and the Bridgemate scoring file
    (travellers.md `#scoring-file`). It also names its hand record by
    `hand_record_id`. Its PBN is byte-identical to the club's own, score tables
    included, so ACBL does lead to the game's per-board rows, through a file
    rather than the page.
  - Note: the tournament site has the same gap. Its Swiss summary pages, such as
    `live.acbl.org/event/NABC263/F30S/4/summary` for the 2026-12-01 NABC Swiss,
    parse to no boards, but each links onward to a `recap` page beside it and to
    a BridgeFinesse match page (`cloud.bridgefinesse.com/ACBLLive/…`). Neither
    has been fetched, so whether either carries per-board rows is unknown.
  - Open question: which route to take — the linked PBN, the scoring file, which
    needs a dependency that reads Access databases, or a per-board view ACBL may
    render from the hand record. No capture so far shows such a view.
- [ ] Confirm against the real store that a date's other game is ruled out.
  - Note: matching now narrows a date's sessions by their opening leads
    (travellers.md `#matching`), but only fixtures and a throwaway tree have
    exercised it. Put the 2026-09-15 afternoon captures back in the store —
    moved out by hand while matching went by date alone — and check that the run
    rules them out rather than merging them into the morning session.
  - Note: the same run should rejoin `santa-clara-fri-morn-pairs-2026-09-04`,
    held until now because its tournament capture matched two sessions of
    2026-09-04. It now matches the morning session alone.
- [ ] Disambiguate a capture that fits two sessions of one date equally well.
      {#multi-session-days}
  - Rationale: matching narrows a date's sessions by their opening leads
    (travellers.md `#matching`), and that narrowing separates any two games with
    different deals. It cannot separate two sessions a capture fits equally
    well, which happens when the capture carries no deals or when both games
    were dealt from one hand record. Such a capture is reported and matched to
    neither, which leaves a manual step.
  - Note: not yet seen. Every stored record carries a deal for every board, and
    no stored capture fits the leads of a sheet from another game. The captures
    on disk that carry no deals carry no boards either, so `traveller_store`
    writes no record for them and matching never sees them (#capture-diagnosis).
  - Note: travellers.md `#matching` says which sources state a session's time. A
    tournament page states its start time, which the parser drops, so that is
    the first tiebreak to reach for where a tournament session is ambiguous.
  - Open question: the event text is the obvious tiebreak, and `session_keys`
    explains why matching on it was rejected — the sources spell one event four
    different ways. A fuzzy tiebreak used only when the date is ambiguous is a
    weaker claim than keying on it, and may be enough.

- [ ] Verify the ACBL club index isn't truncated for older dates.
      `fetch_club_travellers` reads the index via an in-page fetch of the raw
      server HTML, which returned every row for the tournament index (not just
      the DataTables-visible page); the club index uses the identical mechanism,
      so it is expected to hold — but only a recent, top-of-list club date was
      checked. Fetch an older club date and confirm the game is found.
  - Note: the index walk returns all 29 rows, the oldest a year back, so the
    reading is not truncated. What is left to confirm is the fetch of an old
    row's game page.
- [ ] Notice when a club fetch lands on the login page rather than a game. Three
      of the games listed on the club index answer a fetch that has already
      cleared Cloudflare with an `ACBL Login` page, which the fetcher saves as
      the capture. `acbl_club_parsing` then reports `no_page_data`, so nothing
      goes silently wrong downstream, but a login page is not worth keeping as a
      capture.
  - Note: reproducible in a signed-out browser at
    `my.acbl.org/club-results/details/1430431`, and kept under
    `bridge-private/session_analysis/travellers/raw/acbl_club/`. The site
    redirects rather than serving the login page outright — the first fetch dies
    with Playwright's "Execution context was destroyed" and the retry lands on
    the redirect target.
  - Open question: what makes a game gated. Not the club — `1438869` is gated
    and `1441256` is not, both at Palo Alto Duplicate. A game can have more than
    one director and they do not always upload alike, so which director
    published it is the first thing to look at.
- [ ] Escape hatch: an explicit "finalize without traveller" action for a
      session no traveller arrives for.
  - Note: `santa-clara-fri-aft-pairs-2026-09-04` may need it. ACBL's uploads
    broke that day, as a director mentioned, and it is not known whether that
    day's results were ever republished. The only stored capture of that date is
    the morning session's, and it fits only the morning sheet. Until the
    afternoon capture is fetched or this escape hatch lands, every ingest run
    reports `no_capture_of_date_fits` for the afternoon session.
- [ ] Reach `store_travellers`' refresh from a command.
      {#refresh-from-a-command}
  - Rationale: the parameter exists for exactly one job — its docstring says
    "used to validate parser changes" — and no command passes it, so the job it
    exists for takes a hand-written script. Re-reading every stored capture is
    what says whether a parser change moved anything it should not have —
    [travellers.md](travellers.md#testing) describes that check — which makes it
    the check worth reaching for after any parser edit.
  - Open question: a flag on `fetch_travellers`, or a command of its own? The
    flag is the smaller change, but the command's date argument means every run
    fetches, where a re-parse wants no fetch at all.
  - Note: a change to what the store writes needs the same re-read. Adding the
    solved double-dummy tables to every stored record took a hand-written
    `store_travellers(tree, refresh=True)` script again.
- [ ] Retire an ACBL club capture that a corrected upload supersedes.
      {#superseded-acbl-upload}
  - Rationale: ACBL publishes a corrected upload at a new results address, so a
    re-fetch stores the correction beside the stale capture rather than over it.
    Both then match the session, and the join withholds whatever the two
    disagree on. The 2026-11-02 session hit this: a corrected result on board 19
    re-scored the board, and our matchpoints on it stayed unfilled until the
    stale capture was removed by hand. travellers.md `#acquisition` calls a
    re-fetch the whole fix, which holds for the club site's republishing at the
    same address.
  - Note: the fetch already sees which upload is current. On the re-fetch,
    ACBL's index for the date listed only the corrected one, so a fetch could
    retire any stored capture of that date the index no longer lists.
  - Open question: delete the stale capture, or set it aside where the store and
    the matcher skip it?

---

## Ingest

**Goal:** get a scan from the phone onto the Mac and through the pipeline — the
first stage that runs extraction end to end and writes a session to disk.

The spine is `unreviewed.ingest.process_inbox`, run as
`python -m session_analysis.unreviewed.ingest`: `scan_decoding` reads a scan
file into an image and the day it was taken, `unreviewed.ingest.digitize_scan`
carries it through extraction and assembly, and `session_keys` names the result
from its footer. The run also stores newly saved traveller captures and matches
them. spec.md `#ingest` holds the shape — the two idempotency keys, where a
record waits for review, and what becomes of a scan that raises.

**Ingesting a new scan** {#ingesting-a-scan}: an ingest adds no task to this
tracker. A lane starts and settles its sheet in one sitting, so an entry would
only be queued and pruned around it. Nor does a sheet's run-in with a known
problem earn a note on that problem's task: add the sheet as an example only
where it shows the task something new, never as one more occurrence to count.
The lane settles the sheet with the user in chat:

1. Run the whole path first: ingest, then the traveller fetch, then ingest
   again, which reconciles the sheet against what the fetch stored.
2. While the review UI (`#review-ui`) has not landed, raise any detail that
   needs clarifying or review in chat, and apply the user's fixes there.
3. Once every detail is settled, re-fetch the travellers: a site can publish a
   correction hours after the game, as both did on 2026-11-02.
4. Only then save the sheet's transcript as text in the private tree's
   `transcripts/`, where the user opens it, and write its page beside it with
   `transcript --page`. Before writing either, record which seat the user took
   in each direction with
   `python -m session_analysis.unreviewed.seating RECORD NW`, so that both name
   the partners by initials. No sheet or traveller says who sat where, so ask
   alongside step 2's questions.

- [ ] Tell a table misread as two abutting panels from a genuine two-panel form.
  - Rationale: `resolve_sheet_geometry` refuses panels that overlap, but two
    panels reported flush against each other pass — and a single table read as
    two halves then resolves both against the same printed rules, cutting every
    board in two and transcribing it twice. Verified: panels at `[26,600]` and
    `[600,1174]`, each claiming 28 rows, yield 56 row boxes over 29 rules.
    Nothing notices, because the strips double alongside the boards.
  - Open question: the signal is whether the printed rules run continuously
    across the boundary — a genuine form leaves a gutter, a misread one does not
    — which is real new machinery rather than a threshold. Unlikely enough to
    defer: the right-hand half of a single table carries no board numbers, so a
    reading has little reason to call it a panel.

- [ ] Give a match's annotations a place to go. {#match-annotations}
  - Rationale: a teams sheet marks each match in the notes column, away from the
    auction: the running IMP total, circled — `(-15)`, `(+29)` — and the next
    opponents, by names or by team number — `First & First`, `vs. 46`. Nothing
    tells the model what they are, so one read takes them as that board's notes
    and the other ignores them. The running totals alone produced 8 of the 9
    flags the first real tournament run raised, on both sheets.
  - Note: the disagreement is per sheet, not per board. Within one sheet a run
    either takes all of them or none, so a third read breaks no tie — the two
    are reading the sheet differently, not misreading a mark.
  - Note: until they have a place, review drops them from the notes, keeping a
    real note that shares the cell (settled with the user on 2026-12-08). None
    belongs to the row it sits in, and dropping beats tying it to an arbitrary
    board.
  - Open question: what shape they take as structured data. Dropping them
    discards the only written record of the match's progression this pipeline
    would hold: a running total is the cumulative sum of the per-board IMP
    swings, those live in the `MPs` column nothing transcribes, and a teams game
    frequently publishes no traveller to supply them either
    (#capture-diagnosis).
- [ ] Fill in a result the sheet leaves off, from the travellers.
  - Rationale: the user sometimes writes only the contract — `3HW`, `3NE` — and
    review keeps supplying the result by hand, from our traveller row or from
    the score. Where our traveller row agrees on the contract and the declarer,
    reconciliation could fill the result in and say where it came from, leaving
    review only to confirm it.
- [ ] Keep a range's superscript 1 from reading as an alert mark.
      {#superscript-one-as-alert}
  - Rationale: the user writes a notrump range as the last digits of its bounds,
    stacked beside the call — `1N^1_3` for 11–13. A superscript 1 drawn as a
    short stroke reads as `!`, so the call stores as alerted with a one-digit
    announcement (`1N!_4`), and only a `misplaced_alert` issue hints at it.
    Review has corrected it by hand on two sheets, 2026-11-28 and 2026-11-30.
  - Open question: name the pattern in the extraction prompt, or have the parser
    flag an alert mark followed by a one-digit subscript as a likely range.
- [ ] Decide how to mark an insufficient bid that was accepted.
  - Rationale: an insufficient bid stands when the next player accepts it, and
    the auction continues from it. The sheet then rightly records a bid that
    does not outrank the one before, but no notation says it was accepted. On
    2026-12-21, board 18's North bid `1S` over `2D`, the user's partner accepted
    it, and the user wrote `1S!!` for want of a mark. With nothing to go on,
    extraction read the `!!` as an alert, the parser flagged the bid as
    `auction_rank_not_increasing` at high severity, and review cleared the alert
    and settled the flag by hand. The transcript shows a bare `(1S)`, with
    nothing to explain it.
  - Open question: the mark itself, and where the record keeps it. A flag on
    `AuctionEntry` beside `alerted` would let the parser take the bid without
    flagging it, and let the transcript show the acceptance.
- [ ] Keep what the model said, so a parser fix need not re-buy it.
      {#keep-raw-transcriptions}
  - Rationale: `parse_and_assemble_voted_session` consumes both raw model
    responses and stores neither, so a stored record holds only what the parser
    of the day made of them. Fixing the parser therefore cannot reach a session
    already digitized — re-deriving it means paying for the sheet again, and the
    content-hash check means moving the scan back to the inbox to do it.
  - Note: the two parser fixes that landed with the first real run were patched
    into its three records instead, by a throwaway script. That worked only
    because what each fix changed happened to survive in the record: an orphaned
    announcement kept its raw, and a spurious `voting_disagreement` carries both
    candidates in its own message, so the vote could be recomputed. A fix that
    changed how a contract cell is read would have had nothing to work from.
  - Note: the two responses are small JSON blobs beside a record that already
    carries a full grid geometry, so the cost is nearly nothing. Keeping them
    turns a per-fix repair script into one re-derivation step that works for any
    fix.
- [ ] Re-render the one stored transcript under its session's real name.
      {#stale-transcript}
  - Rationale: `transcripts/unnamed-29d1a35e5cfb.txt` is named for what its
    record was called before a date was supplied by hand and it was renamed
    `santa-clara-fri-morn-pairs-2026-09-04`. The name is wrong and stays wrong;
    re-rendering fixes it and the stale file goes.
  - Note: nothing gates it now. The double-dummy and play-quality columns the
    file prints came from the comparison, which has since landed, so
    `python -m session_analysis.unreviewed.transcript` given that record
    re-renders it.
- [ ] Name a dateless session from the scan that carries it. {#date-from-scan}
  - Rationale: a tournament sheet's footer states no date. All eight digitized
    so far leave it blank, across four days of one event, so each files unnamed
    and matches no traveller until a person supplies the date by hand — as two
    of the eight have had done. The date is not missing from the pipeline, only
    from the footer: `scan_decoding` already reads the capture date and hands it
    to assembly as `reference_date`.
  - Note: the footer corroborates the scan. Every one of those eight names a
    weekday in its event text — `tues. aft.`, `Wed. morn.`, `thu. aft.`,
    `fri. aft.` — and every scan's capture date falls on exactly that weekday.
    So the fallback need not be taken on trust: derive the date from the scan,
    then accept it only where the weekday it lands on is the one the event text
    names.
  - Note: that check is what makes it safe, because same-day scanning is a habit
    rather than a rule. The one club sheet in hand was scanned the morning after
    it was played, and its capture date would have dated it a day late — the
    weekday guard rejects exactly that case, and its footer states a date
    anyway.
  - Note: the same guard would catch a misread date, not only a missing one. The
    2026-12-07 footer read as 2025-12-17, a Wednesday, against `mon.` in its own
    event text and a scan taken that Monday.
  - Note: a sheet whose event text names no weekday can still borrow its date
    from another page of its scan. The 2026-12-02 afternoon, `day 1 aft` with no
    date, was dated by hand from the `day 1 morn` page fed with it.
  - Open question: whether a derived date names the session outright or is
    offered to review as a suggestion. It is an inference where a read footer is
    a reading, so the record arguably should say which it got.
  - Open question: whether this or #model-reads-the-date is the answer, or both.
    Deriving is the cheaper and the checkable one — it spends nothing and the
    weekday guard above says when to trust it — but it holds only where the scan
    was taken on the day it records. Having the model infer the date is what
    covers a scan that was not, and a sheet whose event text names no weekday to
    check against.
- [ ] Read a footer handwritten where the form prints none.
      {#footer-without-a-line}
  - Rationale: Baron Barclay's `SS1B` form prints no footer line, so the
    structure pass finds no footer region and extraction leaves the event and
    date empty, as the prompt says to. On 2026-12-01 the player wrote the footer
    in the free space beside the form's copyright line instead, and it went
    unread: the session filed as unnamed and was named by hand.
  - Open question: have the structure pass look for handwriting anywhere below
    the table on a form with no footer line, or leave such a sheet to be named
    in review.
- [ ] Give a board that was never played somewhere to go. {#sit-out-rounds}
  - Rationale: a pairs sheet writes `SIT OUT` across the contract cell of each
    board the round sat out, and nothing recognizes it — the cell is reported as
    `unparseable_contract`, twice on the first pairs sheet digitized. A sit-out
    is not a passout: the board was never played, so it has no contract, no
    lead, and no result to record, where a passout has a real auction that ended
    in four passes.
  - Note: a sit-out is an ordinary entry rather than a failure — a pair sits out
    whenever the field is odd — and yet `unparseable_contract` carries high
    severity, which is what #triage ranks by. So every sit-out would head a
    review queue asking to be corrected while nothing about it is wrong.
  - Note: the lead cell and the contract cell read a struck-through mark
    differently, and the lead cell has it right. A struck-through lead reads as
    recorded-but-not-played, carrying no card and no issue, which is why the
    sit-out boards of santa-clara-fri-morn-pairs-2026-09-04 show a clean
    `lead ---` beside a flagged `?SIT ouT?`. A struck-through contract says the
    board was played and passed out, so the nearest convention the contract cell
    has is the wrong one.
  - Note: `Passout` is nonetheless the shape to follow — a `Resolution` member
    of its own rather than a flag on the envelope, and spelled out by the
    transcript the way `PASSED OUT` is. A sat-out board carries no contract, no
    lead and no matchpoints, and yet carries a deal: it was dealt whether or not
    we played it, so reconciliation fills it like any other.
  - Note: two spellings seen so far: `SIT ouT` twice on 2026-09-04, and
    `SIT OUT` on all three boards of the 2026-10-23 afternoon's sit-out. The
    sheet's capitalization is erratic, so read it case-insensitively and expect
    other wordings rather than pinning to either.
  - Note: `pabc-sect-fri-aft-2026-10-23-p2` settled its sit-out boards, 19 to
    21, by clearing each row and noting the sit-out on the board, so the
    transcript skips them. Once a sit-out has a resolution of its own, those
    three boards want it set.
  - Note: a board can also go unplayed outside a sit-out. Board 15 of the
    2026-12-13 holiday game reads `No PLAY`, and our traveller row scores it
    13.8 of 23, exactly the 60% an average-plus awards, beside a contract of 3C
    by East making 10 tricks that we never played. So the resolution should also
    keep reconciliation from checking the sheet against that row's contract. The
    board stays flagged `unparseable_contract` until it can be set.
- [ ] Let the lead cell say what the sheet says. {#partial-and-marked-leads}
  - Rationale: two forms the sheet really writes both come back as
    `unparseable_lead`, and both are faithful transcriptions rather than
    misreads — confirmed with the player. `oH` is a lead whose suit was seen and
    whose rank was not recalled, and `KoC!` is a lead marked as unusual. The
    model wrote down what was on the page in each case; nothing downstream can
    hold either.
  - Note: neither is covered by the prompt, which asks for "a rank and a suit"
    and lists `!` only as a mark on a call. That silence is the safer failure —
    the model transcribed what it saw instead of inventing a rank — but it is
    worth saying outright, so a later read is not tempted to fill the gap.
  - Note: a third form turned up on 2026-09-18, board 4: `9?oH`, a rank marked
    with a question mark because the player was sure of the suit but not the
    rank. The two extraction runs split over the `?` and the vote dropped it,
    and the player chose to keep `9oH` with no note. Whatever holds a rankless
    lead may want to hold an uncertain rank too, or settle that the mark is not
    worth keeping.
  - Open question: a rankless lead wants either an optional rank on `Card` or a
    partial-card type beside it, and the choice ripples — anything reading a
    lead as a full card has to say what it does with half of one.
  - Open question: what to call the unusual mark. `AuctionEntry.alerted` is the
    nearest parallel and the same `!` glyph, but an alert is a disclosure
    obligation where this is the player's own note to revisit, and
    `flagged_for_discussion` is already taken by the drawn box.
- [ ] Sync scans from Google Drive into the inbox, without anyone copying them.
      {#drive-sync}
  - Worktree: drive-sync
  - Rationale: the transport is settled now — Drive, rather than Syncthing — and
    the scanner app was already settled in practice. What remains is the
    mechanism that lands a scan in the inbox.
  - Note: the inbox stays where it is. This delivers into the private tree's
    existing `scoresheets/inbox/`, so nothing below it moves and spec.md's
    ingest tree is unchanged.
  - Note: re-delivering a scan is harmless by design. The spine is idempotent on
    the content hash before extraction and on the footer after it, so a mirror
    that copies the same file twice costs nothing and spends no second model
    call.
  - Note: whichever mechanism is chosen wants the user's Google credentials at
    some point. Have them authenticate in their own terminal rather than passing
    anything through the session.
  - Note: the scanner app is settled in practice if not in principle — both real
    scans were written by Google's ML Kit document scanner, whose rectifying and
    cropping is what closed the resolution gap that per-row strips were
    introduced to work around.
- [ ] Canonicalize the event slug through an alias table. {#canonical-slug}
  - Rationale: the slug is the footer text normalized literally, so `PABC morn.`
    one week and `PABC Morning` the next give two slugs for one game. Keys stay
    correct — each names its own session — but they read inconsistently across
    weeks.
  - Note: the alias table belongs in `unreviewed.configuration`, alongside the
    settings travellers.md's Configuration section calls for — auto-reconcile
    built that module for the player name, so this adds a table rather than a
    file.
  - Note: an unknown footer should fall back to the literal normalization it
    does today, not fail — a game played once should not need a config edit.
  - Note: `configuration._what_is_wrong` names a rejected setting by the first
    element of its location, which for a table is the table itself, so a blank
    alias reports as `cannot use event_aliases` without saying which one.
    Confirmed against pydantic; worth widening when the table lands.
  - Note: the vote should compare whatever normalization this settles on, not
    the raw footer text. One live sheet reports a high-severity disagreement
    between `Santa Clara Wed. aft teams` and `Santa Clara wed. aft. teams`,
    which differ only in case and a period — and already slug identically, so
    the flag asks a person to resolve a difference that changes nothing.
- [ ] Record which model release read each ingested sheet.
      {#record-ingest-model}
  - Rationale: ingestion names its model by the `opus` alias (spec.md
    #model-alias), so the release that reads a sheet changes whenever the
    installed CLI updates, and nothing on a stored session says which one it
    was. A quality or cost regression after an update would have no trail back
    to the release behind it.
  - Note: the release is already on the stream, as the `system` init event's
    `model` field. `invoke_vision_model` returns only the result's payload, so
    it would need to hand the release back beside it.
  - Note: `models.SheetImage` already records how a session's scan was read, so
    the release belongs there — for the layout reading and for the transcription
    runs, which are separate calls.
  - Note: until then, the CLI's own transcripts name the release behind each
    call, in the `~/.claude/projects/` directory named for the vision model's
    scratch directory. They could backfill the sheets already ingested, for as
    long as the CLI keeps them.

---

## Review UI {#review-ui}

**Goal:** a minimal, standalone tool to correct flagged fields, image beside
parsed value.

- [ ] Choose the tech (FastAPI + htmx, or Gradio).
  - Worktree: review-ui
  - Open question: framework, keybindings, commit semantics — see spec.md
    `#open-questions`.
- [ ] Tell a hand-corrected field from a traveller-sourced one before shipping
      any hand-editing of the reconciled fields. {#corrections-survive-rerun}
  - Worktree: review-ui
  - Rationale: reconciliation owns `deal`, `matchpoints`, `our_pair`, and
    `opponents`, and a re-run rewrites all four — clearing them outright when it
    runs with no traveller, which is what makes a withdrawn capture take its
    enrichment with it. Nothing in the model separates a value a person typed
    from one a traveller supplied, so today a re-run would silently delete a
    correction. Reconciliation is safe on its own, since it is the only writer;
    the hazard arrives with the second writer, which is this UI.
  - Note: whichever way it is solved — a provenance marker per field, a
    corrections overlay applied after the join, or reconciliation declining to
    clear what it did not write — it has to land before hand-editing does, not
    after.
- [ ] Rewrite a pending record where it was read from, before review starts
      renaming records. {#rewrite-where-read}
  - Worktree: review-ui
  - Rationale: `reconcile_pending_sessions` derives its destination from the
    record's contents, as `pending/{stem}.json`, while `read_pending_sessions`
    collects records with `rglob` from anywhere beneath `pending/`. The two
    agree only while every record sits flat under that directory and is named
    for its own key. A record review has renamed is therefore not updated but
    copied: the join writes a second file at the derived name, and one session
    then has two records, which double-count in matching and in
    `_stored_record_stems`.
  - Note: latent today — ingest is the only writer and writes flat, so nothing
    reaches the second path. It goes live with the first rename, and
    `session_keys.record_stem` says review renames the record either way, so
    this belongs before that lands.
  - Note: a rename that rewrites the key and moves the file to the stem the new
    key derives keeps the two agreeing, and the join then updates the record in
    place. Review in chat has renamed that way so far, the 2026-11-07 afternoon
    most recently; the copy needs a rename that changes only one of the two.
  - Note: the fix is to carry each record's own path out of
    `session_matching._read_records` and write back to it, which changes what
    `read_pending_sessions` and `read_stored_travellers` return.
- [ ] Triage-ranked field list with image crop beside the parsed value and
      keyboard accept/fix. {#triage}
  - Worktree: review-ui
  - Note: accepting a finding moves it into `Board.settled_issues`, the one
    place a settled finding survives the next reconciliation run.
  - Note: an unresolved auction token is currently flagged twice with no shared
    identity — once as `unparseable_call` on the `AuctionEntry` itself
    (parsing.py) and again as `unresolved_call` at the board level
    (validation.py). Worth a shared issue-identity scheme (see models.md's open
    question on firming up issue codes) so it isn't listed twice. An unresolved
    opening lead has the same duplication — `unparseable_lead` on the `Lead`
    envelope, `unresolved_lead` again at the board level — and wants the same
    fix.
  - Note: a session has few enough boards that raw issue counts barely move
    triage order either way; `Issue.severity` is the real priority signal, so
    triage should rank by severity, not by a count.
  - Note: not every issue belongs to a board or a field. `store_travellers`
    reports run-level ones — an unrecognized capture, a page that held no boards
    — which have no board to hang on and no image to crop beside, since they are
    about a file rather than a scoresheet row. Triage needs somewhere to show
    them, or they reach nobody.
- [ ] Flag a played board whose row on the sheet reads blank.
      {#blank-row-for-played-board}
  - Rationale: if the model reads a played board's row as blank, the travellers
    still fill in its deal and matchpoints, and nothing flags the missing
    contract. `_cross_check` skips a row with no outcome, and
    `board_not_in_travellers` fires only where no traveller covers the board, so
    the miss is silent.
  - Note: the same change could unflag the converse, which is mild clutter. The
    form has 28 rows and most games play 24, so nearly every pending record
    carries four rows with nothing written, each flagged
    `board_not_in_travellers`. That flag is low severity, so triage ranks them
    last; a blank row no traveller covers is simply an unplayed board.
  - Note: blank rows reach assembly by design: the extraction prompt has the
    model emit an object for every printed row, so strips line up with board
    numbers.
- [ ] Row-level fixups (swap, renumber, reorder) as first-class operations.
  - Worktree: review-ui
- [ ] Re-validate after edits; auto-open or notify after a sheet is processed.
  - Worktree: review-ui
  - Note: `validate_board` appends freshly found issues onto `board.issues`
    unconditionally, with no de-duplication. Re-validating the same board twice
    (an edit that didn't touch the flagged field, or a retry) will accumulate
    duplicate `Issue` entries unless this task also strips prior
    validation-origin issues before re-running the checks.

---

## Reporting

**Goal:** turn a digitized session into something a person reads — the boards as
text, and how the table's result compares with what the deal allowed.

`unreviewed.transcript` reads a stored session back: a summary by role and seat,
a line per board in the sheet's own shorthand, and a table for working out what
the session could have scored.
`python -m session_analysis.unreviewed.transcript` prints the records it is
given, or every stored one, and `--page` writes each as a web page for pasting
into an email, beside its plain text in the private tree's `transcripts/`. The
comparisons themselves, and what their silences mean, are argued in
`unreviewed.double_dummy_comparison`.

- [ ] Score each board in its game's own unit — matchpoints or IMPs — with a
      single unit shared by every board in a session. {#score-in-game-units}
  - Note: only matchpoints exist today, so a board from an IMP game scores
    nothing. They live in `Board.matchpoints`, a traveller row's
    `north_south_matchpoints` and `east_west_matchpoints`, the transcript's
    `mps` cell and `MP%` column, and its could-have table.
  - Note: the unit belongs to a section, not to a capture. The club's 2026-09-14
    files hold the IMP-scored Swiss beside a matchpointed pairs game and label
    both alike: the PBN's `[Scoring]` tag reads `MatchPoints` for the whole
    file, and the HTML heads one score column "IMPs" over both sections. Only
    the HTML recap tells them apart, heading the Swiss's standings "Butler".
    ACBL's page states the unit outright, as `board_scoring_method`.
  - Note: `club_html_parsing` reads matchpoints from the `bcstmp` cells, but the
    2026-09-14 HTML prints its scores — the Swiss's IMPs and the pairs game's
    matchpoints alike — in `bcstimp` cells, so none of them reach the record.
  - Note: a Swiss board has two IMP figures, and the user wants both. The team
    swing against our teammates' table is what the match turned on, and no
    source prints it — it is computed from the two tables. The field swing, our
    pair's result against the field, is what a pair can act on, and the club's
    HTML prints it as Butler IMPs. On board 2 the HTML gives one table's
    North-South pair 12.57 Butler IMPs, where that team's swing is 12, from +730
    at one table and -50 at the other.
  - Note: settled with the user — store both, as two named figures under the
    session's one unit, each able to be absent. A Butler-scored pairs game has
    only the field swing; a teams game whose club prints no Butler column has
    only the team swing. Their provenance differs and is worth keeping visible:
    the field swing is published, while the team swing is computed from the
    match's two tables. The row numbering identifies those tables even where the
    names are wrong.
  - Note: the club's PBN can carry IMPs as well. The 2026-10-12 Swiss's score
    table prints `IMP_NS` and `IMP_EW` after the names, which `_read_row` splits
    out of the row and `_result` does not read.
- [ ] Read our seating from the Bridgemate scoring file, where a game publishes
      one. {#recap-by-player}
  - Note: the user gives the seating at review for now, and
    `python -m session_analysis.unreviewed.seating RECORD NW` stores it on the
    record as `Session.seating`, under `SeatingSource.MANUAL`. The transcript
    names us by initials from it and groups its boards by it, falling back to
    seats for a direction it does not cover. A seating read from the file would
    go in the same field, under a source of its own.
  - Note: no other source says who sat where. The club's PBN carries `[North]`,
    `[South]`, `[East]` and `[West]` tags for every board and leaves all of them
    empty; its names arrive instead from the `ScoreTable`'s `Names_NS` and
    `Names_EW` columns, one field per pair. The club's HTML recap has no
    per-seat markup at all, and an ACBL player entry hangs off a
    `pair_summary_id` with no direction on it.
  - Note: guessing the mapping is worse than leaving it. A wrong guess swaps two
    partners' declaring records silently, and the result looks authoritative.
  - Note: the scoring file records who first sat in each seat, by ACBL player
    number (travellers.md `#scoring-file`). For a session where we keep our
    starting direction, the common case, that settles every board; for one where
    we switch, every board before the switch. Only which partner took which seat
    after a switch stays unknown.
  - Note: ACBL's live results name a player in every seat, in the BBO hand
    viewer link each board carries, but those names are not the seating. For
    2026-11-28 and 29 the links put the user North in both mornings, as the user
    sat, and East in both afternoons, where the user sat West. They look to seat
    a pair's first-listed player North or East every time.
  - Note: on 2026-12-08, 25 records were seated from the hand-edited
    transcripts, each by the one seating whose summary reproduced the
    transcript's rows. The rest had nothing to recover from: no transcript, no
    player rows (the teams sessions and those before 2026-10-17), or rows still
    named by seat (2026-10-12 and 2026-10-15).
  - Open question: whether reading the file earns its cost — a fetch for the
    file and a dependency that reads Access databases — against asking the user
    one question per session.
- [ ] Judge whether a safe opening lead was findable from the auction.
      {#lead-simulation}
  - Rationale: the safe-lead comment says what double dummy found, which can be
    a lead no one would choose. The user wants to tell "safe, but unfindable"
    from "a good idea", by dealing the hidden hands consistent with the auction
    and ranking each lead across the deals.
  - Note: `python -m session_analysis.unreviewed.lead_simulation RECORD BOARD`
    does this for any board `unreviewed.lead_inferences` keeps rules for,
    scoring leads for matchpoints against one another, as the user asked. Rules
    are kept for 2026-12-07 boards 7, 16 and 18, each settled with the user.
  - Note: on those boards the double-dummy-safe leads were the simulation's best
    only on board 7. On 16 and 18 the lead made was at or near the best, and the
    trick it lost cost no matchpoints against the field — so the safe-lead
    comment alone points at mistakes that were not made.
  - Note: the record holds every pass, so each call's seat replays from the
    dealer; on 2026-12-07, 22 of 24 auctions replayed cleanly.
  - Note: deferred refinements the user raised, to make once the basic scoring
    is settled: a slight boost for leads likelier to beat the contract, which
    pays when the opponents bid too high against the field, and a slight penalty
    for risky leads whose results split between big gains and big losses.
  - Open question: how the auction becomes rules in general, rather than by hand
    per board. Rules for recurring calls could move into shared functions named
    for the call, the start of a table of call meanings that drafts a board's
    rules for the user to correct.
  - Open question: whether the transcript's safe-lead comment should carry the
    simulation's verdict, once rules can be drafted for any board.
  - Open question: each lead is scored against every other card in the leader's
    hand, so a long run of cards that fare alike, such as ♠98763, counts several
    times among the comparisons. Scoring against distinct leads instead would
    weigh each choice once; not yet raised with the user.
- [ ] Name a transcript page for its record's file rather than its session key.
      {#page-by-record-stem}
  - Rationale: `transcript --page` writes `<session_key>.html`, but a sheet
    after the first in its scan carries a `-p2` suffix in its record's file name
    and not in its key (`session_keys.record_stem`). The 2026-11-28 and
    2026-11-29 afternoon pages were each renamed by hand to match its record and
    its plain text. Two sheets of one scan sharing a footer, the case the suffix
    exists for, would write one page over the other.
- [ ] Decide whether the transcript should be able to show the sheet's marks on
      demand.
  - Open question: that the transcript leaves out boxes, alert marks, circled
    board numbers, the notes column and announcements is settled, and the
    `unreviewed.transcript` module docstring says so. What is open is whether a
    reader who wants the sheet exactly as written should be able to ask for them
    back, since the preference was given as "no boxes by default". Nothing wants
    them today, so a flag would be built ahead of its use.
- [ ] Refine the `PLAY` column's label. {#play-label}
  - Note: `DD` was settled with the user; `PLAY` was not, and stands as a first
    cut. It names the count taken from the position the opening lead left, so
    the gap between the two columns is what the lead was worth.
- [ ] Decide whether the no-traveller line under the header earns its place.
      {#no-traveller-line}
  - Open question: it fires for every session no traveller has reached, which
    covers a teams game and an unreconciled pairs game alike — the record cannot
    tell those apart. The quieter alternative is to let the empty columns speak
    for themselves, as the matchpoints column already does. Two of the three
    stored sessions are teams games, so it is doing real work today.
- [ ] Check the transcript page in a dark-mode mail program.
      {#dark-mode-mail-check}
  - Note: the page draws gray, blue and red inline, along with the light gray
    dots leading across from each auction, and sets no background. Sources
    report that Apple Mail can leave an explicit color as written while
    darkening an unset background. Why the colors sit where they do is at
    `transcript_layout._EMPHASIS_STYLES`.
  - Note: only the user can run the cheap check — paste a page into a message,
    send it to themselves, and read it with dark mode on in the mail programs
    its readers use. Pasted into Gmail's compose window, the page keeps its
    columns (checked 2026-11-16). Whether a note typed under a line there comes
    out plain, as it does in Chrome, is still unchecked.
  - Open question: if muted or colored text goes dark on dark, either set an
    explicit white background on the board list, or lighten the colors at some
    cost to their contrast against white. Pasting into Gmail likely drops a
    style sheet's dark-mode rules, so the fix has to be written into each
    element.
- [ ] Make the transcript page hold up in Windows Live Mail.
      {#windows-live-mail}
  - Rationale: the user's regular partner reads the emailed transcripts in
    Microsoft Windows Live Mail 16.4.3528.331, the 2012 release.
  - Note: on 2026-12-09 the user judged the simulated preview below basically
    fine, so no fix is urgent.
  - Note: research on 2026-12-09 points to Internet Explorer's oldest mode, IE5
    quirks. Live Mail draws mail with the installed Internet Explorer engine,
    MSHTML 11 on Windows 10 and 11. A program hosting that engine imitates IE7
    unless the registry's `FEATURE_BROWSER_EMULATION` names it
    (https://learn.microsoft.com/en-us/previous-versions/windows/internet-explorer/ie-developer/general-info/ee330730(v=vs.85)),
    and no installer entry for `wlmail.exe` turned up. Imitating IE7, the engine
    gives a page with no doctype IE5 quirks
    (https://learn.microsoft.com/en-us/archive/blogs/ie/interoperable-html5-quirks-mode-in-ie10).
    Gmail's sent message is assumed to carry no doctype; Gmail's "Show original"
    on a sent transcript would confirm it. Campaign Monitor's Live Mail data
    fits no single mode, and how its tests were built is undocumented.
  - Note: what IE5 quirks does to the page, per Microsoft's notes on its CSS
    (https://learn.microsoft.com/en-us/openspecs/ie_standards/ms-css21/06c375a8-100b-433e-ac9b-328aaff84d12
    and neighboring pages). Inline blocks on spans still work, but `min-width`
    is ignored, so every board-line column but the auction's shrinks to its text
    and the columns drift from line to line. A box held to a width grows to fit
    text it cannot wrap, so the first heading pushes the top right of the
    scores. The contracts under `What we could have done` also need `min-width`
    to line up part by part, and without it keep only the gaps between their
    parts. Without flex layout the dotted leaders go, and `all-small-caps` falls
    back to ordinary capitals. Calibri lacks the suit symbols; which font
    Internet Explorer draws them in is unverified. A simulated preview of the
    2026-12-07 transcript, with `simulate_live_mail.py`, the script that made
    it, is in `/Users/Shared/transfer/transcript-preview/`.
  - Open question: which fixes to take, given the IE5 quirks findings. A
    screenshot from the partner remains the real check, since nothing on the Mac
    runs Internet Explorer.

---

## Backlog

Forward-looking items parked until their phase or trigger arrives; their
rationale lives in the design docs' open-question sections —
[spec.md](spec.md#open-questions),
[travellers.md](travellers.md#open-questions), and
[models.md](models.md#open-questions-and-todos).

- [ ] Move off `endplay` to the double-dummy solver's own Python binding, if its
      staleness starts to bite. {#solver-migration}
  - Rationale: `endplay` wraps a copy of Bo Haglund's solver frozen at 2.9.1 and
    has been untouched since March 2025, with a single maintainer. The solver
    itself released 3.0 and 3.1 in 2026 after seven quiet years, and its own
    Python binding is tested against 3.14.
  - Note: not taken now because that binding builds only under Bazel, publishes
    no release assets, and is not on PyPI — a much larger undertaking than a
    dependency pinned to a release tag.
  - Note: `unreviewed.double_dummy_solving` is the project's only seam onto a
    solver, and exists to keep this a one-module change.
  - Note: one point in the old solver's favour. Version 3.0 introduced a bug
    that under-counted tricks after a specified opening lead, fixed in 3.1;
    2.9.1 predates it. So bundling an old solver is a staleness concern here
    rather than a correctness one.
- [ ] Final storage format (queryable DB) and the JSON → DB migration.
  - Note: the canonical models store cards as `Card` objects for uniformity and
    for the in-memory checks. That is roughly an order of magnitude larger than
    the bridge-standard packed form (a hand as `AKQJ.T98.765.432`), and pairs
    are stored inline per row rather than through a session-level roster. Both
    are compactness tradeoffs to weigh when the durable store is designed; they
    do not matter for the transitional JSON.
- [ ] Fix what an ACBL hand record with no double-dummy analysis produces.
      Trigger: a capture with one, or a decision to harden regardless.
      {#acbl-absent-double-dummy}
  - Note: `acbl_notation.double_dummy_tricks` given empty analysis strings
    returns a table of twenty nulls rather than None, which misreports "no
    analysis published" as "analysis published, every cell unknown" —
    `TravellerBoard.double_dummy_tricks` documents None as the former. That is
    the whole of what remains here: a sentinel that lies about which case it is
    in, needing a capture only to confirm what such a record looks like.
  - Note: `club_pbn_parsing._makeable_tricks` settles the same question the
    other way for its own source — a table with no readable rows at all comes
    back as None, not as an empty mapping — so follow it here.
- [ ] Report the scalar fields a capture states unreadably, instead of passing
      them off as unstated. Trigger: a capture that exercises one, or a decision
      to harden regardless. {#silent-none}
  - Note: every parser has a `_number`, `_date`, or `_integer` helper that
    returns None for anything it cannot parse — roughly ten `except ValueError:`
    sites across `club_pbn_parsing`, `club_html_parsing`, `acbl_club_parsing`,
    and `acbl_tournament_parsing`. So a mangled date, score, or matchpoint
    arrives as "the source said nothing", which is the one thing
    `TravellerResult.issues` says it must not be.
  - Note: the reason they are lenient is that each field has a legitimate
    absence spelled in-band, and none of these helpers can tell that absence
    from garbage: an empty field and `??` for a PBN date, `-` for a numeric
    cell. The fix is the shape `club_pbn_parsing._board_from_record` already
    uses for the dealer — match the source's own absence markers first, then
    report whatever is left over.
  - Note: every captured file reads cleanly, so nothing exercises the path
    today. Hardening blind would turn a format change into noise rather than a
    signal, which is why this waits on a trigger.
  - Note: the tournament captures name their two in-band absence markers
    already, so that parser's `_integer` has the concrete list to match against
    when the time comes: `PASS` for a passed-out board and `NS` for a row with
    no result. The same pass should drop that helper's comma stripping, which no
    score in either capture exercises.
  - Open question: what ACBL means by the `NS` a resultless row carries. Across
    858 rows it appears 34 times and `EW` never, always beside a blank contract
    and declarer, zero matchpoints, and a score-correction link reading
    `recordedContract=+&score=NS` where a played row carries a number. The code
    describes what the page does and expands nothing, which is settled; the
    reading itself stays open, and a capture carrying `EW` would answer it.
- [ ] Judge whether an unfilled field plus a prose issue is enough when two
      sources disagree. Trigger: enough reconciled sessions that disagreements
      have actually happened. {#disagreement-in-practice}
  - Rationale: travellers.md asked for the field to carry both candidates, and
    `Board` has nowhere to hold two values, so a disagreement currently leaves
    the field empty and names both accounts in the issue message. That preserves
    everything a person needs but nothing a program can act on — a review UI
    cannot offer "take the ACBL value" without parsing English.
  - Note: no capture on hand exercises this. Both 6/29 captures agree on every
    field of every board, so the path has only ever run against fixtures; how
    often real sources disagree is itself part of what this answers.
  - Note: the fix, if one is wanted, is an envelope per enriched field — the
    shape the sheet models already use for transcription. Worth doing when
    something consumes the candidates, not before.
- [ ] Let the opening lead weigh in when the sheet and the travellers disagree
      on the declarer. {#lead-weighs-in-on-declarer}
  - Rationale: a disputed declarer raises two issues for one fact. On
    2026-09-18, boards 9, 17 and 22 each raised `sheet_declarer_disagreement`,
    which calls neither source authoritative, and a high-severity
    `lead_not_in_leader_hand`, because the lead was checked against the sheet's
    declarer. On all three, the card led sat in the hand at the travellers'
    declarer's left, which is what review then settled on. The deal already held
    the answer the two issues asked a person for.
  - Note: the lead cannot simply decide it. On 2026-09-15 the sheet was right
    against the travellers twice, one of those boards after a lead out of turn,
    as that record's board notes say. What the lead can do is say which
    candidate it fits, in one issue rather than two.
  - Note: the lead has backed the sheet as well as the travellers. On
    2026-10-26, board 1's lead fit the sheet's North against the recap's South,
    and North was right.
- [ ] Judge whether swap detection earns its keep, and whether transpositions
      are the right search. Trigger: several digitized sheets reconciled.
      {#swap-detection-in-practice}
  - Rationale: it searches transpositions of every row pair, which catches the
    swap the 6/29 sheet carried but not a rotation — a skipped row sliding
    everything after it up by one. The argument for stopping there is that a
    rotation misaligns every later board and so announces itself through the
    cross-checks, where a two-row swap disturbs exactly two. Whether that holds
    is a question for real sheets.
  - Note: what to watch is false suggestions rather than missed ones. A
    suggestion a person has to think about and reject costs more than a swap the
    cross-checks would have surfaced anyway.
- [ ] Read the ACBL player number from the configuration rather than from a
      flag.
  - Note: the home exists — `unreviewed.configuration`, built where
    auto-reconcile needed the player name from somewhere. It states both
    settings travellers.md #configuration names, and the ingest command reads
    the name from it. What is left is the one caller still carrying its own:
    `fetch_travellers`'s required `--player-number`.
  - Note: the flag should survive as an override rather than being replaced —
    fetching another player's results is a thing worth being able to do without
    editing a file.
- [ ] Remote-backed, size-tolerant durable store beyond `bridge-private`, if the
      growing game database outgrows the repo.
- [ ] Paper hand records as a traveller source, for sessions with no digital
      traveller — they carry the deal, too.
  - Note: the 2026-10-17 session took this route by hand. Its deals,
    double-dummy tables and par were transcribed into a PBN under
    `travellers/raw/club/transcribed/` in `bridge-private`, which the club PBN
    parser reads unchanged. The store picks a parser by site directory, so the
    capture is filed as a club-website PBN though it came from paper; its header
    comment records the true source.
- [ ] Pianola as a traveller source, for club games that post only there
      (deferred: the sessions currently played don't use it).
- [ ] Transcribe the vendor two-column forms, not only resolve their geometry.
      {#two-column-forms}
  - Rationale: `sheet_geometry` reads both vendor samples correctly — 18+18 rows
    on Bridge Buddy and 16+20 on Baron Barclay, 36 row boxes each in board
    order. Everything after the cut is untried. Both samples are blank, so no
    two-panel sheet has been transcribed, and these forms carry no auction or
    notes columns, which the extraction prompt, the output schema and the parser
    contract all assume. Supporting a format is a form-template decision, not
    only cropping.
  - Note: which layout a session used follows from which sheet was to hand — the
    custom single-column form, or a double-column one provided at the venue —
    and not from the kind of event. Club games and tournaments both turn up
    either way, so this is a live driver rather than a sample-only concern. See
    spec.md `#scope`.
  - Note: the samples are in
    `bridge-private/session_analysis/scoresheets/samples`.
  - Note: a two-panel sheet doubles the strip count — 36 row strips plus a
    footer, against 29 for a single-panel sheet. Above 20 image blocks in one
    request a stricter per-image limit applies, documented as 2000px a side.
    Every image is sized within 2000px regardless (spec.md #image-limits), so
    the count does not change what may be sent.
- [ ] Board-number continuity check in validation — flag a session whose
      transcribed board numbers don't run consecutively from their start.
      {#board-number-continuity}
  - Note: promoted from "maybe". `rules_bounding_rows` documents a hole only
    this can close: a reported grid box shifted bodily by more than half a row
    pitch resolves to the neighbouring run of rules, and the two cases are
    provably indistinguishable from the box alone — at 0.3 and 0.7 of a pitch
    the chosen run sits the same distance from the reported bounds and wins by
    the same margin. Swept on the v4 fixture, drift past about three quarters of
    a pitch resolves one row off with nothing raised: the first strip is the
    printed header row, the last board row is dropped, and the board count still
    matches the strip count so `_counted` stays quiet. Board numbers that stop
    running consecutively are what remains to notice it.
  - Rationale: output-side catch-all for geometry failures no pixel check can
    see — a silently truncated grid (washed-out top rows), a shifted grid (a
    header row voted in as row 1), or `Bd`-column loss (substituted `Vs` numbers
    don't run consecutively).
  - Open question: team games may play non-consecutive board sets, so the check
    may need to be format-aware or advisory-only — part of why this is deferred
    rather than queued.
- [ ] Maybe: teach the PBN reader what a `{}` comment block is. `_read_records`
      ignores one only because no table tag is open while it runs — a block
      placed after a table tag would have its lines read as that table's rows.
  - Rationale: every capture puts its `{}` block in the opening game, ahead of
    any table, so nothing is wrong today. The tolerance is incidental rather
    than intended, which is the part worth fixing or writing down.
  - Open question: fix, or leave the tolerance and record the assumption in
    `_read_records`?
- [ ] Revisit the open questions in
      [models.md](models.md#open-questions-and-todos) as their triggering work
      lands — each is a design decision deferred to the phase that resolves it.
      Resolve or re-defer each rather than letting the section rot.
- [ ] Clear a board's enrichment when no traveller covers it any longer.
  - Rationale: `reconcile_session` rewrites only the issues of a board no
    traveller covers, so a board an earlier run enriched keeps its deal, solved
    table, matchpoints, top and pairs after the capture that covered it is
    withdrawn. `_without_enrichment` clears all of them, but only when no
    traveller remains for the whole session.
  - Note: found by reading the code, not seen in a stored record. It bites only
    when one capture of several is withdrawn, which has not happened yet.
- [ ] Maybe: check a club recap's blank double-dummy cells against the solved
      table too.
  - Rationale: `traveller_store` skips every cell a source left unstated, but on
    the club's HTML recap a blank means fewer than seven tricks, so a solved
    count of seven or more there contradicts the recap.
  - Open question: an unreadable row also leaves its cells blank, and those say
    nothing about the count. Telling the two kinds of blank apart would need the
    parser to mark which cells it failed to read.
- [ ] Trim models.md's Canonical model section to what the code does not say.
  - Rationale: the section gives every field of every model a bullet, and most
    restate the field's comment in models.py, so the two drift apart (CLAUDE.md
    `#canonical-location`). Keep at most a one-sentence definition of each
    field, plus why it exists where the code cannot say; leave the detail —
    where a value comes from, when it is null — to the comment in models.py.
  - Note: `matchpoint_top`'s bullet already has that shape.
- [ ] Check an auction's circles against its turn order when the sheet writes
      every pass. {#circles-alternate}
  - Rationale: with every call written, the two sides take turns, so a break in
    the alternation means a misplaced circle or a missing pass. It caught a
    crossed-out circle transcribed as a real one on 2026-10-26.
  - Note: on 2026-11-13 it would have caught two boards with passes to spare.
    Board 12 held three passes between South's 3NT and East's double, which put
    the double on South; board 17 held four opening passes and an extra one
    after 1C, which put circled bids on West.
  - Note: on 2026-11-29 it caught four boards over two NABC sessions. Two
    auctions lacked the dealer's opening pass, and one left an opponent's 1NT
    uncircled; nothing else noticed those three. The fourth kept a pass the
    player had crossed out, which only the two reads' disagreement flagged.
  - Note: on 2026-12-07, a one-off replay for the lead simulation found boards 3
    and 19 out of turn: a circled call falling to our seats, or the reverse.
    Neither has been checked against the sheet yet.
- [ ] Derive the declarer when the sheet writes every pass.
  - Rationale: models.md `#validation` declines to derive it because passes
    usually go unwritten. With every pass written, the dealer, known from the
    board number, replays the seat rotation.
  - Note: on 2026-11-02 a one-off script replayed all 24 auctions from their
    dealers, and every one fit: each circled bid fell to the opponents, and each
    auction named the travellers' declarer.
  - Note: on 2026-11-13 it would have caught board 9, whose result cell named
    South as declarer of a 3NT North bid first. Nothing else noticed until the
    deals arrived: the opening-lead check then found the leader void in the suit
    led, and the club's recap confirmed North.
  - Note: on 2026-12-01 the replay caught two more, across five sheets. One
    sheet skipped a pass after 3NT, seating the next three of our calls on the
    opponents. Another's result cell named North as declarer of a 6NT South bid
    first. That board was in a Swiss with no traveller, so no other check could
    have caught it.
- [ ] Compare the sheet with a traveller that states scores but no contracts.
  - Rationale: ACBL's club page gives each table's score and matchpoints and no
    contract — none of 2026-11-13's 240 rows carried one. Where it is the only
    traveller, as while the club's site was down that day, the sheet's contracts
    and results meet no check at all. The score they imply is a cheap stand-in:
    `scoring.score_for_contract` computes it, and a one-off script found all 24
    of that session's rows matched.
  - Note: a score confirms the contract, its doubling, the tricks taken, and
    which side declared, but not which partner.

---

## Cleanup

**Goal:** tidy-ups that only make sense once the work they trail has landed.

- [ ] Delete or regenerate `transcripts/unnamed-29d1a35e5cfb.txt` in
      `bridge-private`.
  - Note: no session record carries that name, so regenerating every transcript
    left it alone. It is probably a scan's transcript from before its session
    took a footer key.
- [ ] Look for a shared shape between the two commands. {#shared-command-shape}
  - Rationale: `unreviewed.fetch_travellers` and `ingest` are both
    `python -m session_analysis.<module>` entry points that find the private
    tree, do a pass over it, and print what happened. Two is the first point at
    which a common shape is visible at all.
  - Note: look before extracting. They differ in more than they share — one
    takes arguments and the other none, one reports per source and the other per
    scan — so the answer may well be that they have only the tree lookup in
    common, which is already `private_paths`.
- [ ] Say in one place which sources print full names. {#name-detail-by-source}
  - Rationale: travellers.md's "Two spellings match" passage,
    `reconciliation._name_forms` and `reconciliation._agreed_pair` each list
    which sources print full names and which print surnames, and all three had
    to be edited together when the club HTML's account changed on 2026-09-18.
  - Note: `reconciliation` is still under `unreviewed/`, so its review is a
    natural time to pick one home and point the other two at it.
- [ ] Investigate whether `models` should stop importing the image pipeline.
      {#models-import-direction}
  - Rationale: `SheetImage` holds a `SheetGeometry`, which lives in the module
    that computes it — so `models` imports `sheet_geometry`, and every consumer
    of the canonical models now loads Pillow transitively. `parsing`,
    `validation`, `travellers`, and all four capture parsers pay that cost for
    types they never touch.
  - Note: it is import weight, not a cycle — `sheet_geometry` does not import
    `models` — so nothing is broken. The question is whether the coupling is
    worth removing, not whether it is wrong.
  - Note: the obvious fix inverts it — move `Box` and `SheetGeometry` into
    `models` as canonical types, the way `Card` and `Deal` are shared with
    `travellers`, and have the image pipeline import them from there. That is a
    real refactor: `SheetGeometry` carries a `row_pitch` method and `Box` a
    `width` one, and `sheet_structure` reads `Box` from `sheet_geometry` too.
  - Note: measure before deciding. If Pillow's import cost is negligible for a
    command that loads it anyway, the tidier dependency graph may not earn the
    churn. models.md `#sheet-image` records the reasoning as it stands.

- [ ] Drop the `session_analysis/travellers/` entry from `.gitignore`. The
      directory is gone — the captures live in `bridge-private` now — and the
      entry is kept only as a guard while the traveller code is in flight, in
      case a fetch or parser defaults to writing back into the public repo.
      Remove it once acquisition reads a configured path; the parsers no longer
      need the guard, since they take a capture's contents and write nothing.
  - Note: that precondition is met — `private_paths` locates the private
    checkout and nothing writes into the public repo — so this is ready to do.
  - Note: the entry names a directory, so it does not touch the
    `session_analysis/travellers.py` module beside it. Worth confirming when the
    entry goes, since the two names differ only by the trailing slash.
- [ ] Reorganize the raw captures under
      `bridge-private/session_analysis/travellers/raw/` by date rather than by
      site. They sit under a directory per publishing site, each mirroring that
      site's own path beneath it; a date-first layout would group a session's
      captures across sites together. Decide the scheme (e.g. `<date>/<site>/…`)
      and migrate the existing captures.
  - Note: the site directory is what picks a capture's parser, so it has to stay
    a path component wherever the captures land. A capture's `.url` sidecar has
    to move with it, which moving a whole directory does for free — but a
    migration that renames files one at a time has to carry the sidecar along,
    since the URL is the one piece of provenance nothing can recover afterwards.
