# Harnesses that run against live models and real captures

No harness here is a test. Each needs something the test suite deliberately does
without — a paid model call, or the private captures on disk — so each is run by
hand when there is a reason to. Where a harness measures something, the
measurement is recorded in measurements.md, under the decision it supports.

## Extraction model comparison

A harness for re-running the live comparison behind the extraction model choice.
The measurements it produces are recorded in measurements.md, chiefly under
#model-choice, #effort, and #voting.

**Re-run it when `vision_model_invocation.DEFAULT_MODEL` or `DEFAULT_EFFORT`
moves.** Those figures are measurements of one setting against one alternative,
so a change to either silently invalidates them; the whole point of keeping the
harness is that refreshing them should take a few commands rather than a
rebuild.

`DEFAULT_MODEL` names an alias rather than a release, so it can also move
without an edit here — the alias follows the family forward whenever the CLI
updates. Each run records the release that answered alongside the alias that was
asked for, so a refreshed figure says which release it describes.

### Running it

Every comparison reads one fixed set of strips. Cutting rests on the sheet's
layout reading, and that reading is a model call whose answer varies: two
cuttings of one image are never byte-identical. So the strips are cut once and
saved, and every sweep after that reads the saved set rather than cutting its
own.

First, `cut` a strip set from a scan and save it. The scan is read the way
ingest reads one, so it can be a photo or a scanner app's PDF, as long as it
holds a single sheet.

```sh
PYTHONPATH=. uv run --project . python \
  session_analysis/scratch/strips_model_comparison.py cut \
  --scan ../bridge-private/session_analysis/scoresheets/samples/PXL_20260630_191216837-dewarped.jpg \
  --output-directory /tmp/strips-6-29
```

Then `transcribe` that set at each setting, in one invocation or several. Each
run's raw transcription and its cost and token figures are written as one JSON
file. Write each sweep into its own directory inside the one `cut` wrote, so the
runs sit beside the strips they read.

```sh
PYTHONPATH=. uv run --project . python \
  session_analysis/scratch/strips_model_comparison.py transcribe \
  --strips-from /tmp/strips-6-29 \
  --output-directory /tmp/strips-6-29/sweep-1 \
  --models opus sonnet --efforts high --runs 2
```

Both scripts enforce the fixing. The harness will not cut a new set into a
directory that already holds one, or add runs to a directory whose runs read
other strips or another prompt, and the scoring steps below will not judge such
runs together. `--layout-model` names the model that cuts, defaulting to
`DEFAULT_MODEL`; #cutter-choice says how much that choice matters.

`voted_session_comparison.py` then scores those runs the way the pipeline does —
each model's two runs voted against each other, reporting the issues a review
queue would actually hold.

```sh
PYTHONPATH=. uv run --project . python \
  session_analysis/scratch/voted_session_comparison.py \
  --run-directory /tmp/strips-6-29/sweep-1
```

The vote shows how often a model disagrees with itself, not how often it is
right. A settled session — one reconciled against the travellers and reviewed
with the user — has a record in `bridge-private` that serves as an answer key,
and `settled_session_comparison.py` judges every run's every board cell against
it. For each setting, it reports how many cells all of that setting's runs read
right, how many cell readings across those runs were wrong, and what a run cost.
It then votes each directory's two runs of a setting against each other, as
ingest would, and reports how many boards those votes sent to review and how
many wrong cells they let through unflagged. Last, it lists each cell any run
missed, with how many runs read that cell correctly and what the others read
instead. It takes any number of run directories, one per sweep, so every sweep
over one strip set is judged together.

A cell where review corrected the sheet itself is judged against the ink
instead, as #as-written describes.

It refuses runs whose strips were cut from a different scan than the one the
session was ingested from. Ingest moves each scan into `scoresheets/archive/`,
so `cut` from that copy. The record itself sits in `sessions/pending/` whether
or not it has been settled.

```sh
PYTHONPATH=. uv run --project . python \
  session_analysis/scratch/settled_session_comparison.py \
  --strips-from /tmp/strips-9-24 \
  --run-directories /tmp/strips-9-24/sweep-1 /tmp/strips-9-24/sweep-2 \
  --settled-session ../bridge-private/session_analysis/sessions/pending/<session>.json
```

### Measuring a new setting against the stored workload {#stored-workload}

Settings already measured never need re-running. For each sheet measured,
`bridge-private/session_analysis/model_comparison/` keeps its strip set, its
sweeps of two runs of every setting measured under the current prompt, an
`answer-key.json`, and, where review corrected the sheet, an `as-written.json`.
Some sheets hold five sweeps, for how a setting varies between runs, and others
one, for more kinds of handwriting. A new release or effort needs only its own
runs, written beside the stored ones. Each sheet's directory is laid out as
`cut` and `transcribe` write one, so the commands above take it as it is:

```sh
workload=../bridge-private/session_analysis/model_comparison
for sheet in "$workload"/*/; do
  for sweep in "$sheet"sweep-*/; do
    PYTHONPATH=. uv run --project . python \
      session_analysis/scratch/strips_model_comparison.py transcribe \
      --strips-from "$sheet" --output-directory "$sweep" \
      --models claude-<release> --efforts high --runs 2
  done
done
```

Then judge each sheet's sweeps, the stored runs and the new together, one sheet
at a time:

```sh
PYTHONPATH=. uv run --project . python \
  session_analysis/scratch/settled_session_comparison.py \
  --strips-from "$sheet" --run-directories "$sheet"/sweep-* \
  --settled-session "$sheet/answer-key.json"
```

To compare settings over the whole workload, `workload_comparison.py` judges
every sheet the same way and averages each setting's scores, weighting the
sheets equally. The table in measurements.md #model-choice is its output. It
leaves out, by name, any setting not yet run on every sheet. `--sheets`
restricts it to the sheets named, which is how that table's column for the
dotted sheets was made.

```sh
PYTHONPATH=. uv run --project . python \
  session_analysis/scratch/workload_comparison.py "$workload"
```

- **Name a release, not an alias.** A run's file is named for the model asked
  for, so a run of `sonnet` after the alias moves would overwrite the runs of
  the release it used to name.
- **Leave out `max` effort.** It costs two to four times what `xhigh` does, for
  little gain; measurements.md #effort has the figures.
- **The stored runs hold only while the prompt does.** Each run records a digest
  of the extraction prompt and output schema, and the scoring scripts refuse to
  judge runs read under different ones together. After a prompt change, delete
  the stored sweeps (git keeps them) and re-run the settings still in contention
  over the same strips.
- **A settled sheet's key is a link to its session record**, so a correction in
  review reaches the key too. If the record moves, as it does once its session
  graduates out of `sessions/pending/`, the scoring step fails on the broken
  link until it is re-pointed. measurements.md #sheets says where each key comes
  from.

### What to know before trusting the numbers

- **Cost is per sheet, not per run.** A sheet takes two transcription runs for
  the vote, plus the layout reading that cuts its strips, so a per-run figure
  understates what a sheet costs. The second run is barely cheaper than the
  first: only about 2,900 tokens of the prompt are ever served from cache, and
  the strips go out in full every time.
- **One sweep's dollar figures are rough.** Output tokens swing from run to run,
  enough to move an arm's cost by several cents between two sweeps over the same
  strips — Opus 5 at `medium` cost $0.43 in one and $0.39 in the next. Quote an
  arm's cost averaged over sweeps. Cache order matters much less than it looks:
  a cold run costs about a cent more than a warm one, so `cache_read_tokens` is
  worth checking only to rule it out.
- **One sweep is a first look, not a figure.** Even over a fixed strip set, two
  sweeps of one arm read a cell or two differently — on the 6/29 sheet, 0–2
  cells of 84 — so a difference of that size between two arms is noise until a
  second sweep repeats it. Across different cuttings the differences run larger,
  which is why the set stays fixed.
- **Which model cuts matters less than cutting once** {#cutter-choice}. Row
  edges come out the same from every cutting, since `sheet_geometry` snaps each
  one to a printed line, but the footer's box is the model's reading as given
  and shifts between cuttings; measurements.md #cutter-choice has the figures.
  So keep a set fixed across sweeps; the default cutter serves.

- **Raw-string diffs mislead in both directions.** Some differences vanish in
  parsing (`X` and `*` are the same call) and some spacing differences are fatal
  (`1N2C2D3N` has no seam for the parser to split on). This is why both scoring
  scripts compare parsed values — judge on their output, not on eyeballed
  transcriptions.
- **The answer key vouches only for what was checked.** A settled session is the
  pipeline's own reading with review's corrections applied. Reconciliation
  checks contracts, declarers, results, and leads against the travellers, but an
  alert, a circle, or a note is checked only if a reviewer happened to look. On
  those cells the key holds the reading of whichever model ingested the sheet,
  so it leans toward that model and can share its misreadings. The 9/24 sheet's
  board 22 note, `forcing?`, was settled as `boring!`, the reading Opus 5.5 gave
  in 8 runs of 10. Before crediting a model with such a cell, confirm the answer
  with the user. Having Claude view the crop is no substitute: checking this
  one, it read `boring!` too.
- **A lone dissenter may be right.** When one model repeatedly disagrees with
  the key, check the key before counting the reading against the model. Opus 5.6
  alone read the handwritten corrections to two board numbers on the 6/29 sheet,
  and the key, assembled from other releases' runs, marked it wrong.
- **Judge a run by the ink, not by what happened at the table** {#as-written}. A
  settled record includes corrections to the sheet itself, and a run that reads
  the uncorrected ink faithfully is right. When every run reads a cell the same
  way and the key disagrees, suspect such a correction, and confirm it from the
  strip or with the user. Then list the readings the ink supports in the sheet's
  `as-written.json`, by printed row and cell. Sloppy ink can support several:

  ```json
  { "1": { "lead": ["8oS"] }, "4": { "auction": [". 1N", ". . 1N"] } }
  ```

Real scans carry other club members' names and results, so they live in
`bridge-private` and the output directory belongs outside this repo — see
spec.md #captures-and-pii. measurements.md #sheets names the sheets the figures
were measured on.

## Reconciliation against the stored captures

`reconciliation_against_captures.py` runs the traveller join over the records
`traveller_store` has written, rather than over fixtures. It reports each
capture alone and then the two merged, reconciles a sheet synthesized from them,
seeds the board swap the 6/29 sheet actually carried, and finally runs with no
traveller at all.

```sh
PYTHONPATH=. uv run --project . python \
  session_analysis/scratch/reconciliation_against_captures.py \
  --name 'Your Name'
```

**Re-run it when the join or any capture parser changes.** What it is good for
is the thing fixtures cannot show: that two publishers of one real session merge
without losing a field, and that a seeded swap is found without dragging its
neighbours in with it. The faithful pass agrees by construction — the sheet is
built from the traveller — so read it as a floor, not as evidence.

## Fixture analysis solved from its deals

`published_analysis.py` writes the analysis each traveller fixture publishes:
its double-dummy table, its par, and its opening-lead notes. It derives all
three from the fixture's own deals and writes them in that capture format's
notation; travellers.md `#fixture-analysis` says why.

```sh
PYTHONPATH=. uv run --project . python \
  session_analysis/scratch/published_analysis.py check
PYTHONPATH=. uv run --project . python \
  session_analysis/scratch/published_analysis.py rewrite
```

**Run `check` before trusting `rewrite`.** No source documents its notation, so
every rule the generator follows was inferred from real captures: the order of a
table's cells, its spacing, when two seats are written apart, which leads a note
names. `check` regenerates the analysis of every capture in the private tree and
reports each place it differs from what the source published. Re-run it as
captures accumulate: one unlike any seen so far can break a rule that nothing on
hand has exercised.

**Re-run `rewrite` when a fixture's deal changes.** A new fixture first needs an
entry in the script's table of fixtures, which names each fixture's format. The
rewrite touches the analysis alone and leaves every other byte as it was.
