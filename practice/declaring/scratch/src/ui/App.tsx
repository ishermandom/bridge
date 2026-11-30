// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// The app: deals and bids boards, runs the play with the player declaring
// from South and the robots defending, and reviews each hand afterward.

import { useCallback, useEffect, useRef, useState } from "react";
import { Bidder } from "../bidder/bidder";
import { HandReview, declarerMaximum, reviewHand } from "../game/analysis";
import { Board, dealBoard } from "../game/boards";
import { Vulnerability, formatContract, isVulnerable } from "../model/auction";
import { Card, SEAT_NAMES, Seat, isNorthSouth } from "../model/cards";
import {
  Play,
  PlayedCard,
  currentTrickCards,
  declarerTricks,
  defenderTricks,
  isComplete,
  legalCards,
  nextToPlay,
  remainingHands,
  tricksOf,
  tricksRemaining,
  withCardPlayed,
} from "../model/play";
import { duplicateScore } from "../model/scoring";
import { chooseDefenderCard } from "../robots/defender";
import { SolverPool } from "../solver/solverPool";
import { AuctionView } from "./AuctionView";
import { Credits } from "./Credits";
import { ReviewPanel } from "./ReviewPanel";
import { TableView } from "./TableView";

/** How long a robot's card takes at least, so the player sees it land. */
const ROBOT_PLAY_DELAY_MS = 450;
/** A longer pause before a robot leads, so the finished trick stays in view. */
const ROBOT_LEAD_DELAY_MS = 1000;

type Outcome =
  | { readonly kind: "played" }
  | { readonly kind: "claimed"; readonly claimedTricks: number };

interface Game {
  readonly board: Board;
  readonly play: Play;
  /** Set once the hand is over. */
  readonly outcome: Outcome | undefined;
}

interface Services {
  readonly pool: SolverPool;
  readonly bidder: Bidder;
}

// One set of workers serves the page for its whole life; creating them inside
// a component would start a second set whenever React remounts it.
let services: Services | undefined;
function getServices(): Services {
  services ??= { pool: new SolverPool(), bidder: new Bidder() };
  return services;
}

/** The player controls declarer (South) and dummy (North). */
function isPlayerSeat(seat: Seat): boolean {
  return isNorthSouth(seat);
}

function sleep(milliseconds: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, milliseconds));
}

function afterPlaying(game: Game, card: Card): Game {
  const play = withCardPlayed(game.play, card);
  const outcome: Outcome | undefined = isComplete(play)
    ? { kind: "played" }
    : undefined;
  return { ...game, play, outcome };
}

function newGame(board: Board): Game {
  return {
    board,
    play: { deal: board.deal, contract: board.contract, plays: [] },
    outcome: undefined,
  };
}

export default function App() {
  const { pool, bidder } = getServices();
  const [game, setGame] = useState<Game>();
  const [review, setReview] = useState<HandReview>();
  const [error, setError] = useState<string>();
  const [claimMessage, setClaimMessage] = useState<string>();
  const [thinkingSeat, setThinkingSeat] = useState<Seat>();
  const nextBoard = useRef<Promise<Board> | undefined>(undefined);
  const hasStarted = useRef(false);

  const prepareNextBoard = useCallback(() => {
    const promise = dealBoard(bidder, Math.random);
    // Errors surface when the board is shown, not while it waits unused.
    promise.catch(() => undefined);
    nextBoard.current = promise;
  }, [bidder]);

  const showNextBoard = useCallback(async () => {
    setGame(undefined);
    setReview(undefined);
    setClaimMessage(undefined);
    const promise = nextBoard.current ?? dealBoard(bidder, Math.random);
    nextBoard.current = undefined;
    try {
      const board = await promise;
      setGame(newGame(board));
      prepareNextBoard();
    } catch (failure) {
      setError(`Couldn't deal a board: ${String(failure)}`);
    }
  }, [bidder, prepareNextBoard]);

  useEffect(() => {
    if (!hasStarted.current) {
      hasStarted.current = true;
      void showNextBoard();
    }
  }, [showNextBoard]);

  // The robots' turns: choose a card, wait out the minimum delay, play it —
  // unless the game moved on meanwhile (an undo, say).
  useEffect(() => {
    if (game === undefined || game.outcome !== undefined) {
      return;
    }
    const seat = nextToPlay(game.play);
    if (seat === undefined || isPlayerSeat(seat)) {
      return;
    }
    let isCancelled = false;
    const play = game.play;
    const isLeading = currentTrickCards(play).length === 0;
    const delay =
      isLeading && play.plays.length > 0
        ? ROBOT_LEAD_DELAY_MS
        : ROBOT_PLAY_DELAY_MS;
    const thinkingTimer = setTimeout(() => setThinkingSeat(seat), delay);
    const startedAt = performance.now();

    const run = async () => {
      const card = await chooseDefenderCard(
        play,
        game.board.knowledge,
        pool,
        Math.random,
      );
      const remaining = delay - (performance.now() - startedAt);
      if (remaining > 0) {
        await sleep(remaining);
      }
      if (!isCancelled) {
        setGame((current) =>
          current !== undefined && current.play === play
            ? afterPlaying(current, card)
            : current,
        );
      }
    };
    run()
      .catch((failure: unknown) => {
        if (!isCancelled) {
          setError(`The robot defender failed: ${String(failure)}`);
        }
      })
      .finally(() => {
        clearTimeout(thinkingTimer);
        setThinkingSeat(undefined);
      });
    return () => {
      isCancelled = true;
      clearTimeout(thinkingTimer);
    };
  }, [game, pool]);

  // Once the hand is over, review it double dummy.
  useEffect(() => {
    if (game?.outcome === undefined) {
      return;
    }
    let isCancelled = false;
    reviewHand(game.play, pool)
      .then((result) => {
        if (!isCancelled) {
          setReview(result);
        }
      })
      .catch((failure: unknown) =>
        setError(`The review failed: ${String(failure)}`),
      );
    return () => {
      isCancelled = true;
    };
  }, [game?.outcome, game?.play, pool]);

  if (error !== undefined) {
    return (
      <main className="page">
        <div className="error">
          <p>Something went wrong.</p>
          <pre>{error}</pre>
          <button onClick={() => window.location.reload()}>Reload</button>
        </div>
      </main>
    );
  }
  if (game === undefined) {
    return (
      <main className="page">
        <h1>Declarer practice</h1>
        <p className="muted">
          Shuffling and bidding… The first deal takes a few seconds while the
          robots start up.
        </p>
      </main>
    );
  }

  const { board, play, outcome } = game;
  const toMove = outcome === undefined ? nextToPlay(play) : undefined;
  const isPlayerTurn = toMove !== undefined && isPlayerSeat(toMove);

  const onPlay = (card: Card) => {
    setClaimMessage(undefined);
    setGame((current) =>
      current !== undefined &&
      current.outcome === undefined &&
      current.play === play
        ? afterPlaying(current, card)
        : current,
    );
  };

  const lastPlayerCardIndex = play.plays.findLastIndex((played) =>
    isPlayerSeat(played.seat),
  );
  const onUndo = () => {
    setClaimMessage(undefined);
    setGame({
      ...game,
      play: { ...play, plays: play.plays.slice(0, lastPlayerCardIndex) },
      outcome: undefined,
    });
  };

  const onClaim = async (claimedTricks: number) => {
    const maximum = await declarerMaximum(play, pool);
    if (maximum >= claimedTricks) {
      setClaimMessage(undefined);
      setGame({ ...game, outcome: { kind: "claimed", claimedTricks } });
    } else {
      setClaimMessage(
        `Claim refused: the defense can hold you to ${maximum} of the ` +
          `remaining ${tricksRemaining(play)}.`,
      );
    }
  };

  const onReplay = () => {
    setReview(undefined);
    setClaimMessage(undefined);
    setGame(newGame(board));
  };

  const shownTrick = trickToShow(play);
  const tricks = tricksOf(play);
  const shownWinner =
    shownTrick.length === 4 ? tricks.at(-1)?.winner : undefined;
  const isDummyDown = play.plays.length > 0;
  const hands = outcome === undefined ? remainingHands(play) : play.deal;
  const faceUp =
    outcome === undefined
      ? [isDummyDown, false, true, false]
      : [true, true, true, true];

  return (
    <main className="page">
      <h1>Declarer practice</h1>
      <div className="layout">
        <TableView
          hands={hands}
          faceUp={faceUp}
          trick={outcome?.kind === "claimed" ? [] : shownTrick}
          trickWinner={shownWinner}
          toMove={toMove}
          playable={isPlayerTurn ? legalCards(play) : []}
          onPlay={onPlay}
          status={
            thinkingSeat !== undefined
              ? `${SEAT_NAMES[thinkingSeat]} is thinking…`
              : undefined
          }
        />
        <aside className="side-panel">
          <ContractSummary game={game} />
          <AuctionView auction={board.auction} dealer={board.dealer} />
          {outcome === undefined ? (
            <PlayControls
              play={play}
              isPlayerTurn={isPlayerTurn}
              canUndo={lastPlayerCardIndex >= 0}
              onUndo={onUndo}
              onClaim={onClaim}
              claimMessage={claimMessage}
            />
          ) : (
            <>
              <ResultSummary game={game} outcome={outcome} />
              <div className="controls">
                <button
                  className="primary"
                  onClick={() => void showNextBoard()}
                >
                  Next deal
                </button>
                <button onClick={onReplay}>Replay this deal</button>
              </div>
              <ReviewPanel play={play} review={review} />
            </>
          )}
        </aside>
      </div>
      <Credits />
    </main>
  );
}

/** The trick in progress, or between tricks the one just finished. */
function trickToShow(play: Play): readonly PlayedCard[] {
  const current = currentTrickCards(play);
  if (current.length > 0) {
    return current;
  }
  return tricksOf(play).at(-1)?.cards ?? [];
}

function vulnerabilityText(vulnerability: Vulnerability): string {
  switch (vulnerability) {
    case Vulnerability.None:
      return "None vulnerable";
    case Vulnerability.NorthSouth:
      return "You are vulnerable";
    case Vulnerability.EastWest:
      return "They are vulnerable";
    case Vulnerability.Both:
      return "Both vulnerable";
  }
}

function ContractSummary({ game }: { readonly game: Game }) {
  const { board, play } = game;
  const needed = board.contract.level + 6;
  return (
    <section className="contract">
      <div className="contract-name">
        {formatContract(board.contract)} by South
      </div>
      <div className="muted">
        Dealer {SEAT_NAMES[board.dealer]} ·{" "}
        {vulnerabilityText(board.vulnerability)}
      </div>
      <div className="trick-count">
        You {declarerTricks(play)} · Defense {defenderTricks(play)} · Need{" "}
        {needed}
      </div>
    </section>
  );
}

interface PlayControlsProps {
  readonly play: Play;
  readonly isPlayerTurn: boolean;
  readonly canUndo: boolean;
  readonly onUndo: () => void;
  readonly onClaim: (claimedTricks: number) => Promise<void>;
  readonly claimMessage: string | undefined;
}

function PlayControls({
  play,
  isPlayerTurn,
  canUndo,
  onUndo,
  onClaim,
  claimMessage,
}: PlayControlsProps) {
  const remaining = tricksRemaining(play);
  const [claimCount, setClaimCount] = useState(remaining);
  const [isChecking, setChecking] = useState(false);
  const clampedClaim = Math.min(claimCount, remaining);
  const canClaim = isPlayerTurn && play.plays.length > 0 && !isChecking;

  const submitClaim = async () => {
    setChecking(true);
    try {
      await onClaim(clampedClaim);
    } finally {
      setChecking(false);
    }
  };

  return (
    <section className="controls">
      <button onClick={onUndo} disabled={!canUndo}>
        Undo
      </button>
      <span className="claim">
        Claim{" "}
        <select
          value={clampedClaim}
          onChange={(event) => setClaimCount(Number(event.target.value))}
          disabled={!canClaim}
        >
          {Array.from({ length: remaining + 1 }, (_, count) => (
            <option key={count} value={count}>
              {count}
            </option>
          ))}
        </select>{" "}
        of {remaining}
        <button onClick={() => void submitClaim()} disabled={!canClaim}>
          {isChecking ? "Checking…" : "Claim"}
        </button>
      </span>
      {claimMessage && <p className="claim-message">{claimMessage}</p>}
    </section>
  );
}

function ResultSummary({
  game,
  outcome,
}: {
  readonly game: Game;
  readonly outcome: Outcome;
}) {
  const { board, play } = game;
  const tricks =
    declarerTricks(play) +
    (outcome.kind === "claimed" ? outcome.claimedTricks : 0);
  const needed = board.contract.level + 6;
  const score = duplicateScore(
    board.contract,
    tricks,
    isVulnerable(board.vulnerability, board.contract.declarer),
  );
  const resultText =
    tricks === needed
      ? "made exactly"
      : tricks > needed
        ? `made with ${tricks - needed} overtrick${tricks - needed === 1 ? "" : "s"}`
        : `down ${needed - tricks}`;
  return (
    <section className={`result ${score >= 0 ? "result-made" : "result-down"}`}>
      <div className="result-line">
        {formatContract(board.contract)} {resultText}: {tricks} tricks
      </div>
      <div className="result-score">
        {score > 0 ? "+" : ""}
        {score}
      </div>
    </section>
  );
}
