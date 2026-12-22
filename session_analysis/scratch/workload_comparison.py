# Copyright 2026 Ilya Sherman (ishermandom@)
# SPDX-License-Identifier: MIT
"""Average each setting's scores over every sheet of the stored workload.

`settled_session_comparison.py` judges the runs over one sheet, which says how a
setting (a model at one effort level) reads that sheet's handwriting. Choosing a
setting takes its scores over every sheet, so this script judges each sheet the
same way and averages the results. measurements.md #model-choice quotes them.

Every sheet weighs the same, however many runs it holds: some sheets hold five
times the runs of others, to show how a setting varies between runs, and pooling
the runs would let those sheets' handwriting decide the comparison.

Only settings run on every sheet are averaged. Sheets differ in difficulty, so
an average over fewer of them would measure the choice of sheets as well.
"""

import argparse
import collections
import dataclasses
import pathlib
import statistics
from collections.abc import Iterator, Mapping, Sequence

from session_analysis.models import Session
from session_analysis.scratch import settled_session_comparison

_ANSWER_KEY_NAME = 'answer-key.json'
_AS_WRITTEN_NAME = 'as-written.json'


@dataclasses.dataclass(frozen=True)
class SheetScore:
  """How one setting did on one sheet."""

  # Two transcription runs, as ingest makes. Excludes the layout reading.
  cost_per_sheet: float
  misread_cells_per_run: float
  boards_sent_to_review_per_vote: float
  wrong_cells_let_through_per_vote: float
  # One entry per run, kept apart so that a median can be taken over all sheets.
  run_seconds: tuple[float, ...]


def score_sheet(sheet_directory: pathlib.Path) -> Mapping[str, SheetScore]:
  """Judge every stored run over one sheet, and score each setting on it."""
  settled = Session.model_validate_json(
    (sheet_directory / _ANSWER_KEY_NAME).read_text()
  )
  runs = settled_session_comparison.load_runs(
    sheet_directory, sorted(sheet_directory.glob('sweep-*')), settled
  )
  answers = settled_session_comparison.read_answers(
    settled, sheet_directory / _AS_WRITTEN_NAME
  )
  cells = settled_session_comparison.tally_cells(runs, settled, answers)
  votes = settled_session_comparison.tally_votes(runs, settled, answers)

  scores = {}
  for setting in {run.setting for run in runs}:
    setting_runs = [run for run in runs if run.setting == setting]
    misread_count = sum(
      counts[setting] for cell in cells for counts in cell.misread_runs.values()
    )
    vote = votes[setting]
    scores[setting] = SheetScore(
      cost_per_sheet=2 * statistics.mean(run.cost_usd for run in setting_runs),
      misread_cells_per_run=misread_count / len(setting_runs),
      boards_sent_to_review_per_vote=(
        vote.boards_sent_to_review / vote.vote_count
      ),
      wrong_cells_let_through_per_vote=(
        vote.wrong_cells_let_through / vote.vote_count
      ),
      run_seconds=tuple(run.wall_seconds for run in setting_runs),
    )
  return scores


def report(
  scores_by_sheet: Mapping[str, Mapping[str, SheetScore]],
) -> Iterator[str]:
  """The averages as lines, one per setting, then the settings left out."""
  scores_by_setting: dict[str, list[SheetScore]] = collections.defaultdict(list)
  for sheet_scores in scores_by_sheet.values():
    for setting, score in sheet_scores.items():
      scores_by_setting[setting].append(score)
  width = max(len(setting) for setting in scores_by_setting)
  sheet_count = len(scores_by_sheet)

  yield f'averaged over {sheet_count} sheets: {", ".join(scores_by_sheet)}'
  yield ''
  yield (
    f'{"":{width}}  runs  cost per sheet  misread cells per run'
    '  boards sent to review  wrong cells past the vote  median seconds per run'
  )
  for setting, scores in sorted(scores_by_setting.items()):
    if len(scores) < sheet_count:
      continue
    run_seconds = [second for score in scores for second in score.run_seconds]
    cost = statistics.mean(score.cost_per_sheet for score in scores)
    misread = statistics.mean(score.misread_cells_per_run for score in scores)
    reviewed = statistics.mean(
      score.boards_sent_to_review_per_vote for score in scores
    )
    let_through = statistics.mean(
      score.wrong_cells_let_through_per_vote for score in scores
    )
    yield (
      f'{setting:{width}}  {len(run_seconds):4d}  {f"${cost:.2f}":>14}'
      f'  {misread:21.2f}  {reviewed:21.2f}  {let_through:25.2f}'
      f'  {statistics.median(run_seconds):22.0f}'
    )

  for setting, scores in sorted(scores_by_setting.items()):
    if len(scores) < sheet_count:
      yield ''
      yield (
        f'left out: {setting}, run on only {len(scores)} of'
        f' {sheet_count} sheets'
      )


def sheet_directories(
  workload: pathlib.Path, sheet_names: Sequence[str]
) -> Sequence[pathlib.Path]:
  """The named sheets' directories, or every sheet's when none is named.

  Raises:
    SystemExit: a named sheet, or the whole workload, has no answer key.
  """
  if sheet_names:
    directories = [workload / name for name in sheet_names]
    for directory in directories:
      if not (directory / _ANSWER_KEY_NAME).is_file():
        raise SystemExit(f'{directory} holds no {_ANSWER_KEY_NAME}')
    return directories

  directories = []
  for directory in sorted(path for path in workload.iterdir() if path.is_dir()):
    key = directory / _ANSWER_KEY_NAME
    # A key may be a link to a session record. A broken one is a sheet to
    # repair, not a directory without a key.
    if key.is_symlink() and not key.exists():
      raise SystemExit(f'{key} links to a missing record')
    if key.exists():
      directories.append(directory)
    else:
      print(f'skipped {directory.name}: no {_ANSWER_KEY_NAME}')
  if not directories:
    raise SystemExit(f'no sheet under {workload} holds an {_ANSWER_KEY_NAME}')
  return directories


def main() -> None:
  """Judge the workload's sheets and print each setting's averages."""
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument(
    'workload',
    type=pathlib.Path,
    help='the directory holding one directory per sheet',
  )
  parser.add_argument(
    '--sheets',
    nargs='+',
    default=[],
    help='average only these sheets, each named by its directory',
  )
  arguments = parser.parse_args()

  directories = sheet_directories(arguments.workload, arguments.sheets)
  scores_by_sheet = {
    directory.name: score_sheet(directory) for directory in directories
  }
  for line in report(scores_by_sheet):
    print(line)


if __name__ == '__main__':
  main()
