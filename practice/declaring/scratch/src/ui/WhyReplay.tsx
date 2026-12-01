// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// Showing why a card cost tricks: the table steps through best play by all
// four hands after the card that was played, and after a better one, so the
// player can watch where the tricks go differently.

import { SEAT_NAMES } from "../model/cards";
import { Play, declarerTricks, defenderTricks } from "../model/play";
import { PlayVerdict } from "../game/analysis";
import { CardText } from "./CardFace";

/** Which card a replay's line starts with. */
export enum ReplayLine {
  Played = "played",
  Better = "better",
}

/** A replay in progress, which starts just before a costly card. */
export interface Replay {
  /** The costly card's index among the hand's plays. */
  readonly playIndex: number;
  readonly line: ReplayLine;
  /** How many of the line's cards the table shows: 0 is the costly card's
   * position, 1 shows the costly card or the better one played. */
  readonly step: number;
  /** Each line played out to the last card; undefined while the solver is
   * still working them out. */
  readonly lines: Readonly<Record<ReplayLine, Play>> | undefined;
}

/** The position the table shows during `replay` of a card in `play`. */
export function replayPosition(play: Play, replay: Replay): Play {
  const source = replay.lines?.[replay.line] ?? play;
  return {
    ...source,
    plays: source.plays.slice(0, replay.playIndex + replay.step),
  };
}

/** `replay` moved `cardCount` cards on, or back when negative, within its line. */
export function steppedReplay(replay: Replay, cardCount: number): Replay {
  if (replay.lines === undefined) {
    return replay;
  }
  const lastStep = replay.lines[replay.line].plays.length - replay.playIndex;
  const step = Math.min(lastStep, Math.max(0, replay.step + cardCount));
  return { ...replay, step };
}

interface WhyReplayControlsProps {
  readonly play: Play;
  readonly verdict: PlayVerdict;
  readonly replay: Replay;
  readonly onChange: (replay: Replay) => void;
  readonly onClose: () => void;
}

/** The controls for a replay: which line to watch, and stepping through it. */
export function WhyReplayControls({
  play,
  verdict,
  replay,
  onChange,
  onClose,
}: WhyReplayControlsProps) {
  const { lines, step } = replay;
  const shown = replayPosition(play, replay);
  const lastStep =
    lines === undefined
      ? 0
      : lines[replay.line].plays.length - replay.playIndex;
  const lineButton = (line: ReplayLine) => {
    const card = line === ReplayLine.Played ? verdict.card : verdict.betterCard;
    if (card === undefined) {
      return undefined;
    }
    return (
      <button
        className={replay.line === line ? "selected" : ""}
        aria-pressed={replay.line === line}
        onClick={() => onChange(steppedReplay({ ...replay, line }, 0))}
      >
        <CardText card={card} />{" "}
        {line === ReplayLine.Played ? "as played" : "instead"}
        {lines !== undefined && `: you take ${declarerTricks(lines[line])}`}
      </button>
    );
  };

  return (
    <div className="why-replay">
      <p className="why-replay-title">
        Why {SEAT_NAMES[verdict.seat]}'s <CardText card={verdict.card} /> cost{" "}
        {verdict.cost === 1 ? "a trick" : `${verdict.cost} tricks`}: best play
        by all four hands from here.
      </p>
      <div className="why-replay-lines" role="group" aria-label="Line">
        {lineButton(ReplayLine.Played)}
        {lineButton(ReplayLine.Better)}
      </div>
      <div className="why-replay-steps">
        <button
          disabled={step === 0}
          onClick={() => onChange(steppedReplay(replay, -1))}
        >
          ◀ Back
        </button>
        <button
          disabled={lines === undefined || step === lastStep}
          onClick={() => onChange(steppedReplay(replay, 1))}
        >
          Next ▶
        </button>
        <span className="why-replay-position">
          {lines === undefined
            ? "Working out best play…"
            : positionText(shown, step)}
        </span>
      </div>
      <p className="muted small">
        <span className="why-replay-keys">The arrow keys step too. </span>
        <button className="link-button" onClick={onClose}>
          Done
        </button>
      </p>
    </div>
  );
}

/** Where the replay stands, such as "Trick 5, card 2 · You 4, defense 1". */
function positionText(shown: Play, step: number): string {
  const tally = `You ${declarerTricks(shown)}, defense ${defenderTricks(shown)}`;
  if (step === 0) {
    return `Before the card · ${tally}`;
  }
  const cardsPlayed = shown.plays.length;
  const trickNumber = Math.floor((cardsPlayed - 1) / 4) + 1;
  const cardInTrick = ((cardsPlayed - 1) % 4) + 1;
  return `Trick ${trickNumber}, card ${cardInTrick} · ${tally}`;
}
