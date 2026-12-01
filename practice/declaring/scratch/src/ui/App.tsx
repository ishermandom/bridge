// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// The app: deals and bids boards, runs the play with the player declaring
// from South and the robots defending, and reviews each hand afterward.

import { useCallback, useEffect, useRef, useState } from "react";
import { Bidder } from "../bidder/bidder";
import {
  HandReview,
  declarerMaximum,
  playOutDoubleDummy,
  reviewHand,
} from "../game/analysis";
import { Board, dealBoard } from "../game/boards";
import { defenseSeed, newDealId, seededRandom } from "../game/seeds";
import {
  Contract,
  STRAIN_SYMBOLS,
  Vulnerability,
  isVulnerable,
  strainLetter,
} from "../model/auction";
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
import { dealIdFromUrl, dealLink, showDealInUrl } from "./dealLinks";
import { ReviewPanel } from "./ReviewPanel";
import { TableView } from "./TableView";
import {
  Replay,
  ReplayLine,
  WhyReplayControls,
  replayPosition,
  steppedReplay,
} from "./WhyReplay";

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
  const [replay, setReplay] = useState<Replay>();
  // Lines already worked out for this hand, by the costly card's index.
  const replayLines = useRef(new Map<number, Record<ReplayLine, Play>>());
  const [error, setError] = useState<string>();
  const [claimMessage, setClaimMessage] = useState<string>();
  const [thinkingSeat, setThinkingSeat] = useState<Seat>();
  const nextBoard = useRef<Promise<Board> | undefined>(undefined);
  const shownBoardId = useRef<string | undefined>(undefined);
  const hasStarted = useRef(false);

  const prepareNextBoard = useCallback(() => {
    const promise = dealBoard(bidder, newDealId());
    // Errors surface when the board is shown, not while it waits unused.
    promise.catch(() => undefined);
    nextBoard.current = promise;
  }, [bidder]);

  /**
   * Shows the board deal id `id` names, or the prepared next board when `id`
   * is undefined, and records it in the URL's history as `entry` says.
   */
  const showBoard = useCallback(
    async (id: string | undefined, entry: "push" | "replace" | "none") => {
      setGame(undefined);
      setReview(undefined);
      setReplay(undefined);
      replayLines.current.clear();
      setClaimMessage(undefined);
      let promise: Promise<Board>;
      if (id !== undefined) {
        promise = dealBoard(bidder, id);
      } else {
        promise = nextBoard.current ?? dealBoard(bidder, newDealId());
        nextBoard.current = undefined;
      }
      try {
        const board = await promise;
        shownBoardId.current = board.id;
        setGame(newGame(board));
        if (entry !== "none") {
          showDealInUrl(board.id, entry);
        }
        if (nextBoard.current === undefined) {
          prepareNextBoard();
        }
      } catch (failure) {
        setError(`Couldn't deal a board: ${String(failure)}`);
      }
    },
    [bidder, prepareNextBoard],
  );

  const showNextBoard = useCallback(
    () => showBoard(undefined, "push"),
    [showBoard],
  );

  // Start on the deal the URL names, if any; the URL then shows the board's
  // own id, which differs only when the named deal was passed out.
  useEffect(() => {
    if (!hasStarted.current) {
      hasStarted.current = true;
      void showBoard(dealIdFromUrl(), "replace");
    }
  }, [showBoard]);

  // The browser's back and forward buttons move between deals.
  useEffect(() => {
    const onHistoryMove = () => {
      const id = dealIdFromUrl();
      if (id !== undefined && id !== shownBoardId.current) {
        void showBoard(id, "none");
      }
    };
    window.addEventListener("popstate", onHistoryMove);
    return () => window.removeEventListener("popstate", onHistoryMove);
  }, [showBoard]);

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
        seededRandom(defenseSeed(game.board.id, play)),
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

  // On the last trick every card is forced, so the player's play themselves.
  useEffect(() => {
    if (game === undefined || game.outcome !== undefined) {
      return;
    }
    const seat = nextToPlay(game.play);
    const isLastTrick = tricksRemaining(game.play) === 1;
    if (seat === undefined || !isPlayerSeat(seat) || !isLastTrick) {
      return;
    }
    const play = game.play;
    const [card] = legalCards(play);
    const timer = setTimeout(() => {
      setGame((current) =>
        current !== undefined && current.play === play
          ? afterPlaying(current, card)
          : current,
      );
    }, ROBOT_PLAY_DELAY_MS);
    return () => clearTimeout(timer);
  }, [game]);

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

  // During a replay, the arrow keys step through it and Escape ends it.
  const isReplaying = replay !== undefined;
  useEffect(() => {
    if (!isReplaying) {
      return;
    }
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "ArrowRight") {
        setReplay((current) => current && steppedReplay(current, 1));
      } else if (event.key === "ArrowLeft") {
        setReplay((current) => current && steppedReplay(current, -1));
      } else if (event.key === "Escape") {
        setReplay(undefined);
      } else {
        return;
      }
      event.preventDefault();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [isReplaying]);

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
        <PageTitle />
        <div className="layout">
          <div className="table table-waiting">
            <p className="waiting-message">
              Shuffling and bidding…
              <span className="waiting-detail">
                The first deal takes a few seconds while the robots start up.
              </span>
            </p>
          </div>
          <aside className="side-panel side-panel-waiting" />
        </div>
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
    setReplay(undefined);
    replayLines.current.clear();
    setClaimMessage(undefined);
    setGame(newGame(board));
  };

  // Shows why the card at `playIndex` cost tricks, working out both lines
  // the first time.
  const onShowWhy = (playIndex: number) => {
    const verdict = review?.verdicts[playIndex];
    if (verdict?.betterCard === undefined) {
      return;
    }
    const cached = replayLines.current.get(playIndex);
    setReplay({ playIndex, line: ReplayLine.Played, step: 0, lines: cached });
    // On a phone the record sits below the table, which the replay plays on.
    document
      .querySelector(".table")
      ?.scrollIntoView({ block: "nearest", behavior: "smooth" });
    if (cached !== undefined) {
      return;
    }
    const before = { ...play, plays: play.plays.slice(0, playIndex) };
    Promise.all([
      playOutDoubleDummy(withCardPlayed(before, verdict.card), pool),
      playOutDoubleDummy(withCardPlayed(before, verdict.betterCard), pool),
    ])
      .then(([played, better]) => {
        const lines = {
          [ReplayLine.Played]: played,
          [ReplayLine.Better]: better,
        };
        replayLines.current.set(playIndex, lines);
        setReplay((current) =>
          current?.playIndex === playIndex ? { ...current, lines } : current,
        );
      })
      .catch((failure: unknown) =>
        setError(`The replay failed: ${String(failure)}`),
      );
  };

  // During a replay the table shows the replay's position; otherwise, the
  // hand as played.
  const replayed =
    replay === undefined ? undefined : replayPosition(play, replay);
  const shownPlay = replayed ?? play;

  const shownTrick = trickToShow(shownPlay);
  const completedTricks = tricksOf(shownPlay).filter(
    (trick) => trick.winner !== undefined,
  );
  const shownWinner =
    shownTrick.length === 4 ? completedTricks.at(-1)?.winner : undefined;
  // The trick before the one in the middle: the last completed trick while
  // a new one is under way, or the one before that between tricks.
  const previousTrick =
    currentTrickCards(shownPlay).length > 0
      ? completedTricks.at(-1)
      : completedTricks.at(-2);
  const isDummyDown = play.plays.length > 0;
  const hands =
    replayed !== undefined
      ? remainingHands(replayed)
      : outcome === undefined
        ? remainingHands(play)
        : play.deal;
  const faceUp =
    outcome === undefined
      ? [isDummyDown, false, true, false]
      : [true, true, true, true];

  return (
    <main className="page">
      <PageTitle />
      <div className="layout">
        <TableView
          hands={hands}
          strain={board.contract.strain}
          faceUp={faceUp}
          replayControls={
            replay !== undefined &&
            review !== undefined && (
              <WhyReplayControls
                play={play}
                verdict={review.verdicts[replay.playIndex]}
                replay={replay}
                onChange={setReplay}
                onClose={() => setReplay(undefined)}
              />
            )
          }
          trick={
            outcome?.kind === "claimed" && replayed === undefined
              ? []
              : shownTrick
          }
          trickWinner={shownWinner}
          previousTrick={
            outcome === undefined || replayed !== undefined
              ? (previousTrick?.cards ?? [])
              : []
          }
          previousTrickWinner={previousTrick?.winner}
          toMove={replayed !== undefined ? nextToPlay(replayed) : toMove}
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
              onNewDeal={() => void showNextBoard()}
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
              <ReviewPanel
                play={play}
                review={review}
                replayedIndex={replay?.playIndex}
                onShowWhy={onShowWhy}
              />
            </>
          )}
        </aside>
      </div>
      <Credits />
    </main>
  );
}

/** The app's name, Trickery, with a word on what it's for. */
function PageTitle() {
  return (
    <h1>
      Trickery <span className="tagline">declarer practice</span>
    </h1>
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

/** A contract such as 4♠X, with the strain's symbol in its suit's color. */
function ContractText({ contract }: { readonly contract: Contract }) {
  return (
    <>
      {contract.level}
      <span className={`suit-${strainLetter(contract.strain)}`}>
        {STRAIN_SYMBOLS[contract.strain]}
      </span>
      {contract.doubling}
    </>
  );
}

function ContractSummary({ game }: { readonly game: Game }) {
  const { board, play } = game;
  const needed = board.contract.level + 6;
  return (
    <section className="contract">
      <div className="contract-name">
        <ContractText contract={board.contract} /> by South
      </div>
      <div className="muted">
        Dealer {SEAT_NAMES[board.dealer]} ·{" "}
        {vulnerabilityText(board.vulnerability)}
      </div>
      <div className="trick-count">
        You {declarerTricks(play)} · Defense {defenderTricks(play)} · Need{" "}
        {needed}
      </div>
      <DealIdLine id={board.id} />
    </section>
  );
}

/** The deal's id, with a button that copies a link to the deal. */
function DealIdLine({ id }: { readonly id: string }) {
  const [copyState, setCopyState] = useState<"idle" | "copied" | "failed">(
    "idle",
  );
  const copyLink = async () => {
    try {
      await navigator.clipboard.writeText(dealLink(id));
      setCopyState("copied");
    } catch {
      setCopyState("failed");
    }
    setTimeout(() => setCopyState("idle"), 1500);
  };
  return (
    <div className="deal-id muted">
      Deal <code>{id}</code>
      <button className="link-button" onClick={() => void copyLink()}>
        {copyState === "copied"
          ? "Link copied"
          : copyState === "failed"
            ? "Couldn't copy"
            : "Copy link"}
      </button>
    </div>
  );
}

interface PlayControlsProps {
  readonly play: Play;
  readonly isPlayerTurn: boolean;
  readonly canUndo: boolean;
  readonly onUndo: () => void;
  readonly onClaim: (claimedTricks: number) => Promise<void>;
  readonly onNewDeal: () => void;
  readonly claimMessage: string | undefined;
}

function PlayControls({
  play,
  isPlayerTurn,
  canUndo,
  onUndo,
  onClaim,
  onNewDeal,
  claimMessage,
}: PlayControlsProps) {
  const remaining = tricksRemaining(play);
  // Undefined claims every remaining trick, the usual case.
  const [claimCount, setClaimCount] = useState<number>();
  const [isChecking, setChecking] = useState(false);
  const claimed = Math.min(claimCount ?? remaining, remaining);
  const canClaim = isPlayerTurn && play.plays.length > 0 && !isChecking;

  const submitClaim = async () => {
    setChecking(true);
    try {
      await onClaim(claimed);
    } finally {
      setChecking(false);
    }
  };

  return (
    <section className="play-controls">
      <div className="controls">
        <button onClick={onUndo} disabled={!canUndo}>
          Undo
        </button>
        <button onClick={onNewDeal}>New deal</button>
      </div>
      <div className="controls claim">
        <button onClick={() => void submitClaim()} disabled={!canClaim}>
          {isChecking ? "Checking…" : "Claim"}
        </button>
        <select
          aria-label="Tricks to claim"
          value={claimed}
          onChange={(event) => setClaimCount(Number(event.target.value))}
          disabled={!canClaim}
        >
          {Array.from({ length: remaining + 1 }, (_, count) => (
            <option key={count} value={count}>
              {count === remaining ? `all ${count}` : count}
            </option>
          ))}
        </select>
        <span className="muted">of the remaining tricks</span>
      </div>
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
        <ContractText contract={board.contract} /> {resultText}: {tricks} tricks
      </div>
      <div className="result-score">
        {score > 0 ? "+" : ""}
        {score}
      </div>
    </section>
  );
}
