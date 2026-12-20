import {
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
  type MouseEvent,
  type RefObject,
} from "react";
import { providerName, type Color } from "../game-sources/api";
import { useDocumentVisible } from "../engines/queries";
import { Button, Card } from "../ui/components";
import { MoveInspector } from "./MoveInspector";
import { ViewerAnalysisState } from "./ViewerAnalysisState";
import { players } from "./JobRow";
import {
  classification,
  evaluations,
  inspectMove,
  runLabel,
  viewerRunStatus,
  errorSeverities,
  useViewerData,
  type GameDetail,
  type ReplayPosition,
} from "./viewerData";
import "./viewer.css";

const uuid = /^[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}$/i;
const files = "abcdefgh";
const ranks = "87654321";
const pieceNames: Record<string, string> = {
  k: "king",
  q: "queen",
  r: "rook",
  b: "bishop",
  n: "knight",
  p: "pawn",
};

export function Board({
  position,
  flipped,
  lastMove,
  arrow,
  ply,
}: {
  position: Pick<ReplayPosition, "placement" | "turn"> &
    Partial<Pick<ReplayPosition, "check_square" | "mate">>;
  flipped: boolean;
  lastMove?: string;
  arrow?: string;
  ply: number;
}) {
  const marker = useId();
  const squares = position.placement
    .replaceAll("/", "")
    .replace(/[1-8]/g, (count) => " ".repeat(Number(count)));
  return (
    <div
      className="viewer-board"
      role="group"
      aria-label={`Board at ply ${ply}. ${position.turn} to move${position.mate ? ", checkmate" : position.check_square ? ", check" : ""}.`}
    >
      {Array.from({ length: 64 }, (_, offset) => {
        const index = flipped ? 63 - offset : offset;
        const file = index % 8;
        const rank = Math.floor(index / 8);
        const square = files[file] + ranks[rank];
        const piece = squares[index];
        const kind = piece.toLowerCase();
        const white = piece !== kind;
        const highlighted =
          lastMove?.slice(0, 2) === square || lastMove?.slice(2, 4) === square;
        return (
          <div
            key={square}
            className={`viewer-square ${(file + rank) % 2 ? "dark" : "light"}`}
            data-square={square}
            data-last={highlighted || undefined}
            data-check={position.check_square === square || undefined}
          >
            {piece !== " " && (
              <img
                src={`/assets/chessnut/${white ? "w" : "b"}${kind.toUpperCase()}.svg`}
                alt={`${white ? "White" : "Black"} ${pieceNames[kind]} on ${square}`}
                draggable={false}
              />
            )}
            {offset % 8 === 0 && (
              <span className="viewer-rank" aria-hidden="true">
                {ranks[rank]}
              </span>
            )}
            {offset >= 56 && (
              <span className="viewer-file" aria-hidden="true">
                {files[file]}
              </span>
            )}
          </div>
        );
      })}
      {arrow && <BestMoveArrow uci={arrow} flipped={flipped} marker={marker} />}
    </div>
  );
}

function BestMoveArrow({
  uci,
  flipped,
  marker,
}: {
  uci: string;
  flipped: boolean;
  marker: string;
}) {
  function center(square: string) {
    const file = files.indexOf(square[0]);
    const rank = ranks.indexOf(square[1]);
    return [
      flipped ? 7.5 - file : file + 0.5,
      flipped ? 7.5 - rank : rank + 0.5,
    ];
  }
  const [x1, y1] = center(uci.slice(0, 2));
  const [x2, y2] = center(uci.slice(2, 4));
  return (
    <svg
      className="viewer-arrow"
      viewBox="0 0 8 8"
      role="img"
      aria-label={`Best move arrow from ${uci.slice(0, 2)} to ${uci.slice(2, 4)}`}
    >
      <defs>
        <marker
          id={marker}
          viewBox="0 0 1 1"
          refX="0.9"
          refY="0.5"
          markerWidth="0.55"
          markerHeight="0.55"
          markerUnits="userSpaceOnUse"
          orient="auto"
        >
          <path d="M 0 0 L 1 0.5 L 0 1 Z" fill="currentColor" />
        </marker>
      </defs>
      <line
        x1={x1}
        y1={y1}
        x2={x2}
        y2={y2}
        stroke="currentColor"
        strokeWidth="0.16"
        markerEnd={`url(#${marker})`}
      />
    </svg>
  );
}

function clock(ms: number | null | undefined) {
  if (ms == null) return null;
  const seconds = Math.floor(ms / 1000);
  const fraction = ms % 1000;
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}${fraction ? `.${String(fraction).padStart(3, "0").replace(/0+$/, "")}` : ""}`;
}

function PlayerClock({
  game,
  positions,
  color,
  ply,
}: {
  game: GameDetail;
  positions: ReplayPosition[];
  color: Color;
  ply: number;
}) {
  let index = ply - 1;
  if (index >= 0 && positions[index].turn !== color) index--;
  const recorded = clock(
    index < 0 ? game.initial_clock_ms : game.moves[index]?.clock_remaining_ms,
  );
  return (
    <div className="viewer-row viewer-player">
      <span>
        <strong>
          {game[`${color}_name`] ??
            (color === "white" ? "Unknown White" : "Unknown Black")}
        </strong>
        {game[`${color}_rating`] != null && (
          <small> ({game[`${color}_rating`]})</small>
        )}
        {game.user_color === color && <small> · You</small>}
      </span>
      {recorded !== null && (
        <span className="viewer-clock" aria-label={`${color} recorded clock`}>
          {recorded}
        </span>
      )}
    </div>
  );
}

const severityLabels = {
  blunder: "Blunders",
  mistake: "Mistakes",
  inaccuracy: "Inaccuracies",
};
const severityMarks = { blunder: "??", mistake: "?", inaccuracy: "?!" };

function Timeline({
  values,
  ply,
  errors,
  assessments,
  seek,
}: {
  values: ReturnType<typeof evaluations>;
  ply: number;
  errors: number[];
  assessments: ReadonlyMap<number, ReturnType<typeof classification>>;
  seek: (ply: number) => void;
}) {
  const width = 620;
  const height = 60;
  const inset = 9;
  const span = width - 2 * inset;
  const x = (index: number) =>
    inset + (span * index) / Math.max(1, values.length - 1);
  const y = (cp: number) =>
    height / 2 - Math.max(-1000, Math.min(1000, cp)) * 0.027;
  return (
    <section className="viewer-graph">
      <div className="viewer-row viewer-graph-label">
        <h2>
          Evaluation <span>· White perspective · ±10</span>
        </h2>
        <output className="viewer-value">{values[ply]?.label ?? "—"}</output>
      </div>
      {!values.some(Boolean) ? (
        <div className="viewer-graph-empty">Evaluation not available</div>
      ) : (
        <svg
          viewBox={`0 0 ${width} ${height}`}
          preserveAspectRatio="none"
          role="img"
          aria-label="White-centric evaluation timeline"
          onClick={(event) => {
            const rect = event.currentTarget.getBoundingClientRect();
            const offset = ((event.clientX - rect.left) * width) / rect.width;
            seek(Math.round(((offset - inset) / span) * (values.length - 1)));
          }}
        >
          <line
            className="viewer-gridline"
            x1={inset}
            x2={width - inset}
            y1={y(0)}
            y2={y(0)}
          />
          {values.map((value, index) => {
            if (!value) return null;
            const previous = values[index - 1];
            const assessment = assessments.get(index);
            const error = errors.includes(index);
            return (
              <g key={index}>
                <title>{`Ply ${index}: ${value.label}`}</title>
                {value.kind === "cp" ? (
                  <>
                    {previous?.kind === "cp" && (
                      <line
                        className="viewer-score"
                        x1={x(index - 1)}
                        y1={y(previous.cp)}
                        x2={x(index)}
                        y2={y(value.cp)}
                      />
                    )}
                    <circle
                      className="viewer-point viewer-classification"
                      data-kind={error ? assessment?.kind : undefined}
                      data-suspected={
                        (error && assessment?.suspected) || undefined
                      }
                      cx={x(index)}
                      cy={y(value.cp)}
                      r={error ? 3 : 1.4}
                    />
                  </>
                ) : (
                  <text
                    textAnchor="middle"
                    x={x(index)}
                    y={
                      value.outcome === "white"
                        ? 9
                        : value.outcome === "black"
                          ? 58
                          : 34
                    }
                  >
                    {value.kind === "mate"
                      ? "M"
                      : value.outcome === "draw"
                        ? "½"
                        : "■"}
                  </text>
                )}
              </g>
            );
          })}
          <line
            className="viewer-cursor"
            x1={x(ply)}
            x2={x(ply)}
            y1="1"
            y2={height - 1}
          />
        </svg>
      )}
    </section>
  );
}

export function GameViewer({
  gameId,
  search,
  update,
  backHref,
  goBack,
  headingRef,
}: {
  gameId: string;
  search: string;
  update: (path: string, replace?: boolean) => void;
  backHref: string;
  goBack: (event: MouseEvent<HTMLAnchorElement>) => void;
  headingRef: RefObject<HTMLHeadingElement | null>;
}) {
  const visible = useDocumentVisible();
  const params = new URLSearchParams(search);
  const requestedRun = params.get("run")?.toLowerCase() ?? null;
  const requestedPly = params.get("ply");
  const ply =
    requestedPly === null
      ? 0
      : /^\d+$/.test(requestedPly)
        ? Number(requestedPly)
        : NaN;
  const validGame = uuid.test(gameId);
  const data = useViewerData(
    gameId.toLowerCase(),
    requestedRun,
    validGame,
    visible,
  );
  const { detail, positions, runs, selected, evidence } = data;
  const length = detail?.moves.length ?? 0;
  const validPly =
    Number.isSafeInteger(ply) &&
    ply >= 0 &&
    (!detail || ply <= length) &&
    params.getAll("ply").length <= 1;
  const runError =
    params.getAll("run").length > 1 ||
    (requestedRun !== null &&
      (!uuid.test(requestedRun) || (runs && !selected)));
  const [previewKey, setPreviewKey] = useState<string>();
  const [flip, setFlip] = useState(false);
  const [play, setPlay] = useState(false);
  const playing = play && visible && validPly && ply < length && !!positions;
  const [reviewTab, setReviewTab] = useState<"review" | "moves">("review");
  const tabsId = useId();
  const [filter, setFilter] = useState<(typeof errorSeverities)[number]>();
  const errorList = useRef<HTMLDivElement>(null);
  const currentMove = useRef<HTMLButtonElement>(null);
  const moveList = useRef<HTMLDivElement>(null);
  const position = validPly ? positions?.[ply] : undefined;
  const activeEvidence = runError ? undefined : evidence;
  const values = evaluations(activeEvidence, length + 1);
  const moveEvidence = new Map(
    activeEvidence?.moves.map((move) => [move.ply, move]),
  );
  const assessments = new Map(
    [...moveEvidence].map(([index, move]) => [index, classification(move)]),
  );
  const ownMoves = (positions ?? [])
    .slice(0, length)
    .flatMap((before, index) =>
      before.turn === detail?.user_color ? [index + 1] : [],
    );
  const classified = ownMoves.filter((index) => assessments.get(index));
  const errors = classified.filter((index) => assessments.get(index)?.severity);
  const previousError = errors.filter((index) => index < ply).at(-1);
  const nextError = errors.find((index) => index > ply);
  const selectedMove = moveEvidence.get(ply);
  const observations = new Map(
    activeEvidence?.positions.map((entry) => [entry.id, entry]),
  );
  function inspect(index: number) {
    return inspectMove(
      observations,
      activeEvidence?.principal_variations,
      moveEvidence.get(index),
    );
  }
  function moveText(index: number) {
    const before = positions?.[index - 1];
    const move = detail?.moves[index - 1];
    return before && move
      ? `${before.fullmove}${before.turn === "white" ? "." : "…"} ${move.san}`
      : undefined;
  }
  const inspection = inspect(ply);
  const selectionKey = `${selected?.id}/${ply}/${inspection.best?.uci}`;
  const preview = !!inspection.best && previewKey === selectionKey;
  const boardPly = preview ? ply - 1 : ply;
  const boardPosition = positions?.[boardPly];
  const loadError = data.runError || data.evidenceError;
  const loadingEvidence =
    !runError && !loadError && (!runs || (selected && !activeEvidence));
  const hasEvidence =
    !!activeEvidence &&
    (activeEvidence.positions.length > 0 || activeEvidence.moves.length > 0);
  const partial =
    hasEvidence &&
    (selected?.status !== "completed" ||
      selected.coverage.eligibility !== "eligible" ||
      !selected.coverage.comparable ||
      classified.length < ownMoves.length);
  const runStatus = viewerRunStatus(selected, partial);
  const reviewStatus =
    runError || loadError ? "Unavailable" : !runs ? "Loading" : runStatus;
  const showSummary =
    selected?.status === "completed" && hasEvidence && !runError;
  const flipped = (detail?.user_color === "black") !== flip;
  const moveRows = new Map<number, Partial<Record<Color, number>>>();
  for (const [index, before] of (positions ?? []).slice(0, length).entries()) {
    const row = moveRows.get(before.fullmove) ?? {};
    row[before.turn] = index + 1;
    moveRows.set(before.fullmove, row);
  }

  const href = useCallback(
    (next: number, run: string | null) => {
      const query = new URLSearchParams();
      if (run !== null) query.set("run", run);
      if (next !== 0) query.set("ply", String(next));
      return `/analysis/games/${gameId}${query.size ? "?" + query : ""}`;
    },
    [gameId],
  );
  const seek = useCallback(
    (next: number) => {
      setPlay(false);
      setPreviewKey(undefined);
      update(href(Math.min(length, Math.max(0, next)), requestedRun), validPly);
    },
    [href, length, requestedRun, update, validPly],
  );

  useEffect(() => {
    function stop() {
      setPlay(false);
      setPreviewKey(undefined);
    }
    window.addEventListener("popstate", stop);
    return () => window.removeEventListener("popstate", stop);
  }, []);

  useEffect(() => {
    if (!position) return;
    function keyboard(event: KeyboardEvent) {
      if (
        event.defaultPrevented ||
        event.altKey ||
        event.ctrlKey ||
        event.metaKey ||
        event.shiftKey ||
        (event.target instanceof HTMLElement &&
          event.target.closest(
            "select, input, textarea, [role=tab], [contenteditable], [role=dialog], .sidebar",
          ))
      )
        return;
      const keys: Record<string, number> = {
        ArrowLeft: ply - 1,
        ArrowRight: ply + 1,
        Home: 0,
        End: length,
      };
      if (!Object.hasOwn(keys, event.key)) return;
      event.preventDefault();
      seek(keys[event.key]);
    }
    window.addEventListener("keydown", keyboard);
    return () => window.removeEventListener("keydown", keyboard);
  }, [length, ply, position, seek]);

  useEffect(() => {
    if (!playing) return;
    const timer = setTimeout(() => {
      if (ply + 1 === length) setPlay(false);
      update(href(ply + 1, requestedRun), true);
    }, 850);
    return () => clearTimeout(timer);
  }, [href, length, playing, ply, requestedRun, update]);

  useEffect(() => {
    const list = reviewTab === "moves" ? moveList.current : errorList.current;
    const move =
      reviewTab === "moves"
        ? currentMove.current
        : list?.querySelector('[aria-current="step"]');
    if (!list) return;
    if (ply === 0) list.scrollTop = 0;
    if (!move) return;
    const viewport = list.getBoundingClientRect();
    const row = move.getBoundingClientRect();
    if (row.top < viewport.top || row.bottom > viewport.bottom)
      list.scrollTop +=
        row.top - viewport.top - (list.clientHeight - row.height) / 2;
  }, [ply, positions, reviewTab, filter]);

  return (
    <section className="game-viewer">
      <nav className="viewer-breadcrumb" aria-label="Game review location">
        <a
          href="/analysis"
          onClick={backHref === "/analysis" ? goBack : undefined}
          aria-label="Analysis overview"
        >
          Analysis
        </a>
        <span aria-hidden="true">›</span>
        <a
          href="/analysis/games"
          onClick={backHref === "/analysis/games" ? goBack : undefined}
          aria-label="Game library"
        >
          Games
        </a>
        <span aria-hidden="true">›</span>
        {["/analysis/performance", "/analysis/weaknesses"].includes(
          backHref.split("?")[0],
        ) && (
          <>
            <a href={backHref} onClick={goBack}>
              {backHref.startsWith("/analysis/weaknesses")
                ? "Weaknesses"
                : "Performance"}
            </a>
            <span aria-hidden="true">›</span>
          </>
        )}
        <strong aria-current="page">Game review</strong>
      </nav>
      <header className="viewer-header">
        <div>
          <h1 ref={headingRef} tabIndex={-1}>
            {detail ? players(detail) : "Game viewer"}
          </h1>
          {detail && (
            <p>
              {[
                providerName[detail.primary_source.provider],
                detail.played_on,
                [detail.time_class, detail.time_control]
                  .filter(Boolean)
                  .join(" "),
                detail.time_control === null && detail.initial_clock_ms !== null
                  ? `Initial time ${clock(detail.initial_clock_ms)}`
                  : null,
                detail.user_color === "white" ? "Played White" : "Played Black",
                detail.result,
              ]
                .filter(Boolean)
                .join(" · ")}
            </p>
          )}
        </div>
        {detail && (
          <div className="viewer-run">
            <select
              aria-label="Analysis run"
              disabled={runs?.length === 0 && !runError}
              value={requestedRun ?? ""}
              onChange={(event) => {
                setPlay(false);
                setFilter(undefined);
                setPreviewKey(undefined);
                update(href(validPly ? ply : 0, event.target.value || null));
              }}
            >
              <option value="">
                {runs?.some(
                  (run) =>
                    viewerRunStatus(run) === "Complete" &&
                    run.coverage.eligibility === "eligible" &&
                    run.coverage.comparable,
                )
                  ? "Latest eligible analysis"
                  : runs?.length
                    ? "Automatic selection"
                    : runs
                      ? "Not analyzed"
                      : "Loading runs…"}
              </option>
              {runError && requestedRun !== null && !selected && (
                <option value={requestedRun}>Invalid run</option>
              )}
              {runs?.map((run) => (
                <option value={run.id} key={run.id}>
                  {runLabel(run)}
                </option>
              ))}
            </select>
          </div>
        )}
      </header>
      {!validGame && <p role="alert">Invalid game reference.</p>}
      {data.gameError && (
        <p role="alert">
          {data.gameError}{" "}
          <Button onClick={data.retryGame}>Retry game request</Button>
        </p>
      )}
      {validGame && !detail && !data.gameError && (
        <p role="status">Loading game…</p>
      )}
      {!validPly && (
        <p role="alert">
          Invalid ply reference.
          {detail && (
            <>
              {" "}
              Valid positions are 0–{length}.{" "}
              <Button onClick={() => seek(0)}>Go to first position</Button>
            </>
          )}
        </p>
      )}
      {runError && (
        <p role="alert">Invalid analysis run reference for this game.</p>
      )}
      {data.runError && (
        <p role="alert">
          {data.runError}{" "}
          <Button onClick={data.retryHistory}>Retry run history</Button>
        </p>
      )}
      {data.evidenceError && !runError && (
        <p role="alert">
          {data.evidenceError}{" "}
          <Button onClick={data.retryEvidence}>Retry analysis request</Button>
        </p>
      )}
      {detail && (
        <>
          {position && boardPosition && positions ? (
            <div className="viewer-grid">
              <Card className="viewer-replay">
                <PlayerClock
                  game={detail}
                  positions={positions}
                  color={flipped ? "white" : "black"}
                  ply={boardPly}
                />
                <div className="viewer-board-slot">
                  <Board
                    position={boardPosition}
                    flipped={flipped}
                    lastMove={detail.moves[boardPly - 1]?.uci}
                    arrow={preview ? inspection.best?.uci : undefined}
                    ply={boardPly}
                  />
                </div>
                <PlayerClock
                  game={detail}
                  positions={positions}
                  color={flipped ? "black" : "white"}
                  ply={boardPly}
                />
                <div className="viewer-controls">
                  <div className="viewer-transport">
                    <Button
                      aria-label="First position"
                      disabled={ply === 0}
                      onClick={() => seek(0)}
                    >
                      ⏮
                    </Button>
                    <Button
                      aria-label="Previous move"
                      disabled={ply === 0}
                      onClick={() => seek(ply - 1)}
                    >
                      ‹
                    </Button>
                    <Button
                      aria-label={playing ? "Pause replay" : "Play replay"}
                      disabled={ply === length}
                      onClick={() => {
                        setPreviewKey(undefined);
                        setPlay(!playing);
                      }}
                    >
                      {playing ? "Ⅱ" : "▶"}
                    </Button>
                    <Button
                      aria-label="Next move"
                      disabled={ply === length}
                      onClick={() => seek(ply + 1)}
                    >
                      ›
                    </Button>
                    <Button
                      aria-label="Last position"
                      disabled={ply === length}
                      onClick={() => seek(length)}
                    >
                      ⏭
                    </Button>
                    <Button
                      aria-label="Flip board"
                      aria-pressed={flip}
                      onClick={() => setFlip(!flip)}
                    >
                      ↻
                    </Button>
                  </div>
                  <span
                    className="viewer-position"
                    data-preview={preview || undefined}
                  >
                    {preview ? "Best move preview" : `${ply} / ${length}`}
                  </span>
                  <div className="viewer-error-nav">
                    <Button
                      aria-label="Previous error"
                      disabled={previousError === undefined}
                      onClick={() =>
                        previousError !== undefined && seek(previousError)
                      }
                    >
                      ‹ Error
                    </Button>
                    <Button
                      aria-label="Next error"
                      disabled={nextError === undefined}
                      onClick={() => nextError !== undefined && seek(nextError)}
                    >
                      Error ›
                    </Button>
                  </div>
                </div>
                <Timeline
                  values={values}
                  ply={ply}
                  errors={errors}
                  assessments={assessments}
                  seek={seek}
                />
              </Card>
              <Card className="viewer-review-panel">
                <div
                  className="viewer-tabs"
                  role="tablist"
                  aria-label="Game review"
                >
                  {(["review", "moves"] as const).map((tab) => (
                    <Button
                      key={tab}
                      id={`${tabsId}-${tab}`}
                      role="tab"
                      aria-controls={`${tabsId}-panel-${tab}`}
                      aria-selected={reviewTab === tab}
                      tabIndex={reviewTab === tab ? 0 : -1}
                      onClick={() => setReviewTab(tab)}
                      onKeyDown={(event) => {
                        const other = tab === "review" ? "moves" : "review";
                        const next = {
                          ArrowLeft: other,
                          ArrowRight: other,
                          Home: "review",
                          End: "moves",
                        } as const;
                        if (!Object.hasOwn(next, event.key)) return;
                        event.preventDefault();
                        const target = next[event.key as keyof typeof next];
                        setReviewTab(target);
                        document.getElementById(`${tabsId}-${target}`)?.focus();
                      }}
                    >
                      {tab === "review" ? "Review" : "Moves"}
                    </Button>
                  ))}
                  <span
                    className="viewer-status"
                    role="status"
                    data-status={reviewStatus}
                  >
                    {loadingEvidence && selected?.status === "completed"
                      ? "Loading"
                      : reviewStatus}
                  </span>
                </div>
                <div
                  role="tabpanel"
                  id={`${tabsId}-panel-review`}
                  aria-labelledby={`${tabsId}-review`}
                  hidden={reviewTab !== "review"}
                  tabIndex={0}
                >
                  {showSummary ? (
                    <>
                      <div className="viewer-row viewer-summary">
                        <h2>Your errors</h2>
                        <small
                          title={
                            partial
                              ? "Some errors may be missing from the saved evidence."
                              : undefined
                          }
                        >
                          {partial && "Partial · "}
                          {classified.length} / {ownMoves.length} classified
                        </small>
                      </div>
                      <div
                        className="viewer-tiles"
                        aria-label="Filter by severity"
                      >
                        {errorSeverities.map((severity) => {
                          const group = errors.filter(
                            (index) =>
                              assessments.get(index)?.severity === severity,
                          );
                          const suspected = group.filter(
                            (index) => assessments.get(index)?.suspected,
                          ).length;
                          return (
                            <Button
                              key={severity}
                              className="viewer-tile"
                              aria-pressed={filter === severity}
                              onClick={() =>
                                setFilter(
                                  filter === severity ? undefined : severity,
                                )
                              }
                            >
                              <strong
                                className="viewer-classification"
                                data-kind={severity}
                              >
                                {group.length - suspected}
                              </strong>
                              <span>{severityLabels[severity]}</span>
                              <small>
                                {suspected
                                  ? `+ ${suspected} suspected`
                                  : "Confirmed"}
                              </small>
                            </Button>
                          );
                        })}
                      </div>
                      <div className="viewer-row viewer-list-heading">
                        <h3>Review mistakes</h3>
                        {filter ? (
                          <Button onClick={() => setFilter(undefined)}>
                            Show all
                          </Button>
                        ) : (
                          <small>Best engine move</small>
                        )}
                      </div>
                      <div className="viewer-error-groups" ref={errorList}>
                        {errors.some(
                          (index) =>
                            !filter ||
                            assessments.get(index)?.severity === filter,
                        ) ? (
                          errorSeverities
                            .filter(
                              (severity) => !filter || severity === filter,
                            )
                            .map((severity) => {
                              const group = errors.filter(
                                (index) =>
                                  assessments.get(index)?.severity === severity,
                              );
                              if (!group.length) return null;
                              return (
                                <section key={severity}>
                                  <h3>{severityLabels[severity]}</h3>
                                  {group.map((index) => {
                                    const assessment = assessments.get(index);
                                    const best = inspect(index).best?.san;
                                    return (
                                      <Button
                                        key={index}
                                        className="viewer-error-row"
                                        aria-label={`${moveText(index)}, ${assessment?.label}`}
                                        aria-current={
                                          index === ply ? "step" : undefined
                                        }
                                        data-suspected={
                                          assessment?.suspected || undefined
                                        }
                                        onClick={() => seek(index)}
                                      >
                                        <span>
                                          {moveText(index)}{" "}
                                          <small
                                            className="viewer-classification"
                                            data-kind={severity}
                                            data-suspected={
                                              assessment?.suspected || undefined
                                            }
                                            aria-hidden="true"
                                          >
                                            {severityMarks[severity]}
                                          </small>
                                        </span>
                                        <small
                                          className="viewer-classification"
                                          data-kind={severity}
                                          data-suspected={
                                            assessment?.suspected || undefined
                                          }
                                        >
                                          {assessment?.label}
                                        </small>
                                        <small className="viewer-best">
                                          {best ?? "—"}
                                        </small>
                                      </Button>
                                    );
                                  })}
                                </section>
                              );
                            })
                        ) : (
                          <p className="viewer-empty">
                            {filter
                              ? "No errors of this severity."
                              : partial
                                ? "No errors in classified moves."
                                : "No errors identified."}
                          </p>
                        )}
                      </div>
                    </>
                  ) : (
                    <ViewerAnalysisState
                      key={selected?.id}
                      gameId={detail.id}
                      runId={selected?.id}
                      status={
                        loadingEvidence && selected?.status === "completed"
                          ? "Loading"
                          : reviewStatus
                      }
                      visible={visible}
                      onChange={(runId) => {
                        data.refreshAfterCommand();
                        setPlay(false);
                        setPreviewKey(undefined);
                        setFilter(undefined);
                        if (runId !== selected?.id) update(href(ply, runId));
                      }}
                    />
                  )}
                </div>
                <div
                  role="tabpanel"
                  id={`${tabsId}-panel-moves`}
                  aria-labelledby={`${tabsId}-moves`}
                  hidden={reviewTab !== "moves"}
                  tabIndex={0}
                >
                  <div className="viewer-row viewer-summary">
                    <h2>All moves</h2>
                    <small>{length} half-moves</small>
                  </div>
                  <div
                    className="viewer-moves"
                    ref={moveList}
                    aria-label="Game moves"
                  >
                    {[...moveRows].map(([number, row]) => (
                      <div className="viewer-move-row" key={number}>
                        <small>
                          {number}
                          {row.white ? "." : "…"}
                        </small>
                        {(["white", "black"] as const).map((color) => {
                          const movePly = row[color];
                          if (movePly === undefined)
                            return <span key={color} />;
                          const move = detail.moves[movePly - 1];
                          const assessment = assessments.get(movePly);
                          return (
                            <button
                              type="button"
                              className="viewer-move"
                              key={color}
                              ref={movePly === ply ? currentMove : null}
                              aria-current={
                                movePly === ply ? "step" : undefined
                              }
                              aria-label={`${number}${color === "white" ? "." : "…"} ${move.san}${assessment ? `, ${assessment.label}` : ""}`}
                              onClick={() => seek(movePly)}
                            >
                              <strong>{move.san}</strong>
                              {assessment && (
                                <small
                                  className="viewer-classification"
                                  data-kind={assessment.kind}
                                  data-suspected={
                                    assessment.suspected || undefined
                                  }
                                >
                                  {assessment.label}
                                </small>
                              )}
                            </button>
                          );
                        })}
                      </div>
                    ))}
                  </div>
                </div>
                {hasEvidence && (showSummary || reviewTab === "moves") && (
                  <MoveInspector
                    move={selectedMove}
                    played={moveText(ply)}
                    inspection={inspection}
                    current={values[ply]?.label}
                    preview={preview}
                    togglePreview={() => {
                      setPlay(false);
                      setPreviewKey(preview ? undefined : selectionKey);
                    }}
                  />
                )}
              </Card>
            </div>
          ) : (
            !positions &&
            !data.gameError && <p role="status">Loading replay…</p>
          )}
        </>
      )}
    </section>
  );
}
