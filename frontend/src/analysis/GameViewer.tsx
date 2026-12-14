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
import { players } from "./JobRow";
import {
  classification,
  evaluations,
  inspectMove,
  runLabel,
  significantPlies,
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

function Board({
  position,
  flipped,
  lastMove,
  arrow,
  ply,
}: {
  position: ReplayPosition;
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

function player(game: GameDetail, color: Color) {
  return [
    game[`${color}_name`] ??
      (color === "white" ? "Unknown White" : "Unknown Black"),
    game[`${color}_rating`] == null ? null : `(${game[`${color}_rating`]})`,
  ]
    .filter(Boolean)
    .join(" ");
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
    <div className="analysis-row viewer-player">
      <strong>{player(game, color)}</strong>
      {recorded !== null && (
        <span aria-label={`${color} recorded clock`}>{recorded}</span>
      )}
    </div>
  );
}

function Timeline({
  values,
  ply,
  seek,
}: {
  values: ReturnType<typeof evaluations>;
  ply: number;
  seek: (ply: number) => void;
}) {
  const width = 640;
  const x = (index: number) =>
    32 + ((width - 48) * index) / Math.max(1, values.length - 1);
  const y = (cp: number) => 84 - Math.max(-1000, Math.min(1000, cp)) * 0.06;
  return (
    <Card className="viewer-graph">
      <div className="analysis-row">
        <h2>Evaluation timeline</h2>
        <small>White-centric · ±10 pawns</small>
      </div>
      {!values.some(Boolean) ? (
        <p>Evaluation unavailable.</p>
      ) : (
        <>
          <svg
            viewBox={`0 0 ${width} 170`}
            role="img"
            aria-label="White-centric evaluation timeline"
            onClick={(event) => {
              const rect = event.currentTarget.getBoundingClientRect();
              const offset = ((event.clientX - rect.left) * width) / rect.width;
              seek(
                Math.round(
                  ((offset - 32) / (width - 48)) * (values.length - 1),
                ),
              );
            }}
          >
            {[1000, 0, -1000].map((cp) => (
              <g key={cp}>
                <text x="0" y={y(cp) + 4}>
                  {cp > 0 ? "+" : ""}
                  {cp / 100}
                </text>
                <line
                  className="viewer-gridline"
                  x1={32}
                  x2={width - 16}
                  y1={y(cp)}
                  y2={y(cp)}
                />
              </g>
            ))}
            <text x="0" y="12">
              M
            </text>
            <text x="0" y="161">
              M
            </text>
            <line
              className="viewer-cursor"
              x1={x(ply)}
              x2={x(ply)}
              y1="4"
              y2="166"
            />
            {values.map((value, index) => {
              if (!value) return null;
              const previous = values[index - 1];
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
                        className="viewer-point"
                        cx={x(index)}
                        cy={y(value.cp)}
                        r={index === ply ? 5 : 3}
                      />
                    </>
                  ) : (
                    <text
                      textAnchor="middle"
                      x={x(index)}
                      y={
                        value.outcome === "white"
                          ? 16
                          : value.outcome === "black"
                            ? 163
                            : 84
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
          </svg>
          <small>M = mate · ■ = terminal win · ½ = terminal draw</small>
        </>
      )}
    </Card>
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
  const currentMove = useRef<HTMLButtonElement>(null);
  const moveList = useRef<HTMLDivElement>(null);
  const position = validPly ? positions?.[ply] : undefined;
  const activeEvidence = runError ? undefined : evidence;
  const values = evaluations(activeEvidence, length + 1);
  const errors = significantPlies(activeEvidence).filter(
    (index) => index > 0 && index <= length,
  );
  const previousError = errors.filter((index) => index < ply).at(-1);
  const nextError = errors.find((index) => index > ply);
  const moveEvidence = new Map(
    activeEvidence?.moves.map((move) => [move.ply, move]),
  );
  const selectedMove = moveEvidence.get(ply);
  const lastMove = detail?.moves[ply - 1];
  const inspection = inspectMove(activeEvidence, selectedMove, lastMove?.uci);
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
      !selected.coverage.comparable);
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
            "select, input, textarea, [contenteditable], [role=dialog], .sidebar",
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
    const list = moveList.current;
    const move = currentMove.current;
    if (!list) return;
    if (ply === 0) list.scrollTop = 0;
    if (!move) return;
    const viewport = list.getBoundingClientRect();
    const row = move.getBoundingClientRect();
    if (row.top < viewport.top || row.bottom > viewport.bottom)
      list.scrollTop +=
        row.top - viewport.top - (list.clientHeight - row.height) / 2;
  }, [ply, positions]);

  return (
    <section className="game-viewer">
      <a href={backHref} onClick={goBack}>
        ← {backHref === "/analysis" ? "Analysis overview" : "Game library"}
      </a>
      <header className="viewer-header">
        <h1 ref={headingRef} tabIndex={-1}>
          {detail ? players(detail) : "Game viewer"}
        </h1>
        {detail && (
          <p>
            {[
              providerName[detail.primary_source.provider],
              detail.primary_source.pgn_filename,
              detail.played_on,
              detail.time_class,
              detail.time_control,
              detail.time_control === null && detail.initial_clock_ms !== null
                ? `Initial time ${clock(detail.initial_clock_ms)}`
                : null,
              detail.rated === null ? null : detail.rated ? "Rated" : "Casual",
              detail.user_color === "white" ? "Played White" : "Played Black",
              detail.result,
              detail.termination,
            ]
              .filter(Boolean)
              .join(" · ")}
          </p>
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
          <Button onClick={data.retryEvidence}>Retry evidence request</Button>
        </p>
      )}
      {detail && (
        <>
          <div className="viewer-run">
            <label htmlFor="viewer-run">Analysis run</label>
            <select
              id="viewer-run"
              value={requestedRun ?? ""}
              onChange={(event) => {
                setPlay(false);
                setPreviewKey(undefined);
                update(href(validPly ? ply : 0, event.target.value || null));
              }}
            >
              <option value="">
                {runs?.length
                  ? "Automatic selection"
                  : runs
                    ? "Imported only"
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
            {!runError && selected && <small>{runLabel(selected)}</small>}
          </div>
          {position && boardPosition && positions ? (
            <div className="viewer-grid">
              <Card className="viewer-board-panel">
                <PlayerClock
                  game={detail}
                  positions={positions}
                  color={flipped ? "white" : "black"}
                  ply={boardPly}
                />
                <Board
                  position={boardPosition}
                  flipped={flipped}
                  lastMove={detail.moves[boardPly - 1]?.uci}
                  arrow={preview ? inspection.best?.uci : undefined}
                  ply={boardPly}
                />
                <PlayerClock
                  game={detail}
                  positions={positions}
                  color={flipped ? "black" : "white"}
                  ply={boardPly}
                />
                <div className="analysis-actions viewer-controls">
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
                <p>
                  {preview
                    ? "Preview · position before the played move"
                    : `Position ${ply} / ${length}`}
                  {boardPosition.mate
                    ? " · Checkmate"
                    : boardPosition.check_square
                      ? " · Check"
                      : ""}
                  {!preview && lastMove?.elapsed_ms != null
                    ? ` · Move time ${clock(lastMove.elapsed_ms)}`
                    : ""}
                </p>
                <div className="analysis-actions">
                  <Button
                    disabled={previousError === undefined}
                    onClick={() =>
                      previousError !== undefined && seek(previousError)
                    }
                  >
                    Previous error
                  </Button>
                  <Button
                    disabled={nextError === undefined}
                    onClick={() => nextError !== undefined && seek(nextError)}
                  >
                    Next error
                  </Button>
                </div>
              </Card>
              <Card className="viewer-moves-panel">
                <h2>Moves</h2>
                {(detail.opening || detail.eco) && (
                  <small>
                    {[detail.eco, detail.opening].filter(Boolean).join(" · ")}
                  </small>
                )}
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
                        if (movePly === undefined) return <span key={color} />;
                        const move = detail.moves[movePly - 1];
                        const label = classification(moveEvidence.get(movePly));
                        return (
                          <button
                            type="button"
                            className="viewer-move"
                            key={color}
                            ref={movePly === ply ? currentMove : null}
                            aria-current={movePly === ply ? "step" : undefined}
                            aria-label={`${number}${color === "white" ? "." : "…"} ${move.san}${label ? `, ${label}` : ""}`}
                            onClick={() => seek(movePly)}
                          >
                            <strong>{move.san}</strong>
                            {label && <small>{label}</small>}
                          </button>
                        );
                      })}
                    </div>
                  ))}
                </div>
              </Card>
              <MoveInspector
                evidence={activeEvidence}
                move={selectedMove}
                played={lastMove?.san}
                inspection={inspection}
                current={
                  values[ply]?.label ??
                  (loadingEvidence ? "Loading evidence…" : "Unavailable")
                }
                preview={preview}
                togglePreview={() => {
                  setPlay(false);
                  setPreviewKey(preview ? undefined : selectionKey);
                }}
              />
              <Timeline values={values} ply={ply} seek={seek} />
              <Card className="viewer-errors">
                <h2>Significant errors</h2>
                {loadingEvidence && <p>Loading evidence…</p>}
                {!loadingEvidence && !hasEvidence && (
                  <p>Analysis unavailable.</p>
                )}
                {partial && (
                  <p>
                    Partial evidence. Some significant errors may be missing.
                  </p>
                )}
                {hasEvidence && !partial && errors.length === 0 && (
                  <p>No significant errors identified.</p>
                )}
                {errors.length > 0 && (
                  <ul>
                    {errors.map((index) => {
                      const before = positions[index - 1];
                      const label = classification(moveEvidence.get(index));
                      return (
                        <li key={index}>
                          <Button
                            aria-current={index === ply ? "step" : undefined}
                            onClick={() => seek(index)}
                          >
                            {before.fullmove}
                            {before.turn === "white" ? "." : "…"}{" "}
                            {detail.moves[index - 1].san}
                            {label ? ` · ${label}` : ""}
                          </Button>
                        </li>
                      );
                    })}
                  </ul>
                )}
              </Card>
            </div>
          ) : (
            !positions &&
            !data.gameError && <p role="status">Loading replay…</p>
          )}
          {detail.notes && (
            <Card>
              <h2>Game notes</h2>
              <p>{detail.notes}</p>
            </Card>
          )}
        </>
      )}
    </section>
  );
}
